#include "llama-blin.h"

#include "llama-cparams.h"
#include "llama-graph.h"
#include "llama-impl.h"
#include "llama-model.h"

#include "../ggml/src/ggml-backend-impl.h"
#include "../ggml/src/ggml-impl.h"

#include <algorithm>
#include <array>
#include <climits>
#include <cstring>
#include <queue>
#include <stdexcept>
#include <unordered_map>

//
// ghosts
//

static void * ghost_base(ggml_backend_buffer_t) { return (void *) (uintptr_t) 0x10000; }  // never read nor written
static void   ghost_memset(ggml_backend_buffer_t, ggml_tensor *, uint8_t, size_t, size_t) {}
static void   ghost_set(ggml_backend_buffer_t, ggml_tensor *, const void *, size_t, size_t) {}
static void   ghost_get(ggml_backend_buffer_t, const ggml_tensor *, void * data, size_t, size_t size) { memset(data, 0, size); }
static bool   ghost_cpy(ggml_backend_buffer_t, const ggml_tensor *, ggml_tensor *) { return true; }
static void   ghost_clear(ggml_backend_buffer_t, uint8_t) {}

static const char * ghost_name(ggml_backend_buffer_type_t) { return "elsewhere"; }
static size_t ghost_alignment(ggml_backend_buffer_type_t) { return 32; }

static ggml_backend_buffer_t ghost_alloc(ggml_backend_buffer_type_t buft, size_t size) {
    ggml_backend_buffer_i i = {};
    i.get_base      = ghost_base;
    i.memset_tensor = ghost_memset;
    i.set_tensor    = ghost_set;
    i.get_tensor    = ghost_get;
    i.cpy_tensor    = ghost_cpy;
    i.clear         = ghost_clear;
    return ggml_backend_buffer_init(buft, i, nullptr, size);
}

ggml_backend_buffer_type_t llama_blin_ghost() {
    static ggml_backend_buffer_type type = [] {
        ggml_backend_buffer_type t = {};
        t.iface.get_name      = ghost_name;
        t.iface.alloc_buffer  = ghost_alloc;
        t.iface.get_alignment = ghost_alignment;
        return t;
    }();
    return &type;
}

static const ggml_tensor * root(const ggml_tensor * t) { return t->view_src ? t->view_src : t; }

bool llama_blin_is_ghost(const ggml_tensor * t) {
    const ggml_tensor * r = root(t);
    return r->buffer && ggml_backend_buffer_get_type(r->buffer) == llama_blin_ghost();
}

bool llama_blin_is_table(const std::string & name) {
    return name == "token_embd.weight" || name == "output.weight" || name == "per_layer_token_embd.weight" ||
           name == "value_embd.weight" || name == "position_embd.weight" || name == "token_types.weight";
}

//
// which layers each node of a graph depends on
//

static constexpr int NONE = INT_MIN;

// The layer of a weight (blk.12.attn_q.weight) or of a cache (cache_k_l12), NONE if it belongs to no layer
static int layer_of(const char * name) {
    int il = 0;
    if (sscanf(name, "blk.%d.", &il) == 1) {
        return il;
    }
    const size_t n = strlen(name);
    size_t i = n;
    while (i > 0 && isdigit((unsigned char) name[i - 1])) {
        --i;
    }
    if (i == n || i == 0) {
        return NONE;
    }
    // some models rename their caches, as in conv_states_all-12
    return name[i - 1] == '-' || (i > 1 && name[i - 1] == 'l' && name[i - 2] == '_') ? atoi(name + i) : NONE;
}

static bool is_view_op(ggml_op op) {
    return op == GGML_OP_VIEW || op == GGML_OP_RESHAPE || op == GGML_OP_PERMUTE || op == GGML_OP_TRANSPOSE;
}

struct blin_graph {
    int n_layer;
    int64_t n_tokens;

    std::vector<ggml_tensor *> nodes;
    std::vector<std::vector<int>> src;   // nodes only, the leaves have no layer before them
    std::vector<std::vector<int>> user;
    std::vector<int> lo, hi;  // the first and the last layer whose weights or memory the node itself uses, or NONE
    std::vector<int> top;     // the last layer it depends on: -1 = the input tables only, n_layer = the output head,
                              // NONE = nothing that a machine alone would hold: every machine makes its own
    std::vector<std::string> id;  // the same on every machine and for every size of batch
    std::vector<char> words;  // reads the words themselves, which only the first machine knows

    blin_graph(ggml_cgraph * gf, int n_layer, int64_t n_tokens) : n_layer(n_layer), n_tokens(n_tokens) {
        const int n = gf->n_nodes;
        nodes.assign(gf->nodes, gf->nodes + n);
        src.resize(n);
        user.resize(n);
        lo.assign(n, NONE);
        hi.assign(n, NONE);
        top.assign(n, NONE);
        id.resize(n);
        words.assign(n, 0);
        std::unordered_map<const ggml_tensor *, int> at;
        std::unordered_map<std::string, int> times;
        at.reserve(n);
        for (int i = 0; i < n; ++i) {
            const ggml_tensor * t = nodes[i];
            at[t] = i;
            bool table = false;
            const auto use = [&](const ggml_tensor * r) {
                if (!r->buffer) {
                    return;  // an input or a constant: every machine makes its own
                }
                int il = layer_of(r->name);
                if (il == NONE) {
                    table = table || llama_blin_is_table(r->name);
                    return;
                }
                il = std::min(il, n_layer);
                lo[i] = lo[i] == NONE ? il : std::min(lo[i], il);
                hi[i] = std::max(hi[i], il);
            };
            for (const ggml_tensor * s : t->src) {
                if (!s) {
                    continue;
                }
                const auto it = at.find(s);
                if (it == at.end()) {
                    words[i] = words[i] || strcmp(root(s)->name, "inp_tokens") == 0;
                    use(root(s));
                } else if (src[i].empty() || src[i].back() != it->second) {
                    src[i].push_back(it->second);
                    user[it->second].push_back(i);
                    top[i] = std::max(top[i], top[it->second]);
                }
            }
            if (t->view_src) {
                use(t->view_src);
            }
            if (table) {  // the same one may be used before the first layer and after the last one
                const int il = top[i] == NONE ? -1 : top[i] >= n_layer - 1 ? n_layer : top[i];
                lo[i] = lo[i] == NONE ? il : std::min(lo[i], il);
                hi[i] = std::max(hi[i], il);
            }
            top[i] = std::max(top[i], hi[i]);

            id[i] = strncmp(t->name, "node_", 5) == 0 ? format("%s-%d", ggml_op_name(t->op), top[i]) : t->name;
            const int k = times[id[i]]++;
            if (k) {
                id[i] += format("#%d", k);
            }
        }
    }

    // Numbers per token, 0 if the tensor is not made of one row per token
    int64_t width(int i) const {
        const ggml_tensor * t = nodes[i];
        if ((t->type != GGML_TYPE_F32 && t->type != GGML_TYPE_I32) || !ggml_is_contiguous(t) || root(t)->buffer) {
            return 0;
        }
        const int64_t total = ggml_nelements(t);
        int64_t rows = 1;
        for (int d = GGML_MAX_DIMS - 1; d >= 0 && rows < n_tokens; --d) {
            rows *= t->ne[d];
        }
        return rows == n_tokens && total % n_tokens == 0 ? total/n_tokens : 0;
    }

    std::vector<int> cut(int c, std::string & why, const std::vector<llama_blin_part> * known = nullptr) const;
};

static llama_blin_part part_of(const blin_graph & g, int i, int rank) {
    llama_blin_part p = {};
    snprintf(p.name, sizeof(p.name), "%s", g.id[i].c_str());
    p.width = g.width(i);
    p.rank  = rank;
    p.ids   = g.nodes[i]->type == GGML_TYPE_I32;
    return p;
}

// The cheapest set of nodes that separates the layers before c from the layers from c on, the earliest one of them.
// With one or two tokens many tensors look like rows of tokens: `known` is the cut found with the trial batch.
std::vector<int> blin_graph::cut(int c, std::string & why, const std::vector<llama_blin_part> * known) const {
    const int n = nodes.size();
    std::vector<char> left(n, 0), right(n, 0), from(n, 0), to(n, 0);
    for (int i = n - 1; i >= 0; --i) {  // computed before the cut: what uses its layers, and all it takes
        left[i] = left[i] || (lo[i] != NONE && lo[i] < c);
        if (left[i]) {
            for (int s : src[i]) {
                left[s] = top[s] != NONE;
            }
        }
    }
    for (int i = 0; i < n; ++i) {  // computed after it: what uses its layers, and all that follows
        right[i] = hi[i] >= c;
        from[i] = left[i];
        for (int s : src[i]) {
            right[i] = right[i] || right[s];
            from[i]  = from[i]  || from[s];
        }
        if (left[i] && right[i]) {
            why = format("layer %d and the ones before it need each other (%s)", c, nodes[i]->name);
            return {};
        }
    }
    for (int i = n - 1; i >= 0; --i) {
        for (int u : user[i]) {
            to[i] = to[i] || right[u] || to[u];
        }
    }
    for (int i = 0; i < n; ++i) {  // DeepSeek V4 chooses the experts of its first layers by the word
        if (words[i] && (right[i] || (to[i] && !from[i]))) {
            why = format("the layers from %d on read the words themselves (%s)", c, nodes[i]->name);
            return {};
        }
    }

    // the few nodes around the cut
    std::vector<int> at, slot(n, -1);
    for (int i = 0; i < n; ++i) {
        bool in = !right[i] && from[i] && to[i];
        if (in && left[i]) {  // what only the left side uses is of no interest
            in = false;
            for (int u : user[i]) {
                in = in || right[u] || (!left[u] && to[u]);
            }
        }
        if (in) {
            slot[i] = at.size();
            at.push_back(i);
        }
    }

    // maximum flow, one unit of capacity per number: vertex v is the edge 2v -> 2v + 1
    struct edge { int to; int64_t cap; };
    const int64_t INF = INT64_MAX/4;
    const int S = 2*at.size(), T = S + 1;
    std::vector<edge> edges;
    std::vector<std::vector<int>> out(T + 1);
    const auto link = [&](int a, int b, int64_t cap) {
        out[a].push_back(edges.size()); edges.push_back({b, cap});
        out[b].push_back(edges.size()); edges.push_back({a, 0});
    };
    for (int v = 0; v < (int) at.size(); ++v) {
        const int i = at[v];
        const int64_t w = width(i);
        const bool can = w > 0 && (!known || std::any_of(known->begin(), known->end(), [&](const llama_blin_part & p) {
            return p.width == w && id[i] == p.name;
        }));
        link(2*v, 2*v + 1, can ? w : INF);
        if (left[i]) {
            link(S, 2*v, INF);
        }
        for (int u : user[i]) {
            if (right[u]) {
                link(2*v + 1, T, INF);
            } else if (slot[u] >= 0) {
                link(2*v + 1, 2*slot[u], INF);
            }
        }
    }
    std::vector<int> via;
    int64_t flow = 0;
    while (true) {
        via.assign(T + 1, -1);
        std::queue<int> q;
        q.push(S);
        via[S] = -2;
        while (!q.empty() && via[T] == -1) {
            const int a = q.front();
            q.pop();
            for (int e : out[a]) {
                if (edges[e].cap > 0 && via[edges[e].to] == -1) {
                    via[edges[e].to] = e;
                    q.push(edges[e].to);
                }
            }
        }
        if (via[T] == -1) {
            break;
        }
        int64_t add = INF;
        for (int b = T; b != S; b = edges[via[b]^1].to) {
            add = std::min(add, edges[via[b]].cap);
        }
        if (add == INF) {
            std::string path;
            for (int b = T; b != S; b = edges[via[b]^1].to) {
                if (b != T && b % 2 == 0) {
                    path = std::string(nodes[at[b/2]]->name) + (path.empty() ? "" : " > ") + path;
                }
            }
            why = format("layer %d needs something of the ones before it that is not made of rows of numbers, one per token (%s)", c, path.c_str());
            return {};
        }
        for (int b = T; b != S; b = edges[via[b]^1].to) {
            edges[via[b]].cap     -= add;
            edges[via[b] ^ 1].cap += add;
        }
        flow += add;
    }
    std::vector<int> res;
    for (int v = 0; v < (int) at.size(); ++v) {
        if (via[2*v] != -1 && via[2*v + 1] == -1) {
            res.push_back(at[v]);
        }
    }
    if (res.empty()) {
        why = format("nothing goes from the layers before %d to the ones after", c);
    }
    return res;
}

std::vector<llama_blin_costs> llama_blin_weigh(ggml_cgraph * gf, const llama_model & model, int64_t n_tokens) {
    const int n_layer = model.hparams.n_layer();
    const blin_graph g(gf, n_layer, n_tokens);
    std::vector<llama_blin_costs> all(n_layer + 2);
    llama_blin_costs * res = all.data() + 1;
    for (int il = 1; il < n_layer; ++il) {
        std::string why;
        const std::vector<int> cut = g.cut(il, why);
        if (!why.empty()) {
            LLAMA_LOG_INFO("BLIN: no cut before layer %d: %s\n", il, why.c_str());
        }
        for (int i : cut) {
            res[il].before.push_back(part_of(g, i, res[il].before.size()));
        }
    }
    const auto at = [&](const ggml_tensor * t) {
        const int il = layer_of(t->name);
        return il != NONE ? std::min(il, n_layer) : t == model.output || strncmp(t->name, "output", 6) == 0 ? n_layer : -1;
    };
    bool drafts = false;
    for (const auto & [name, t] : model.tensors_by_name) {
        if (t == model.per_layer_tok_embd && model.hparams.blin_on_disk) {
            res[-1].cost.reads = ggml_nbytes(t);  // 209 GB for DeepSeek V4.1 Flash, of which a word reads 48 rows: it stays on the disk of the first machine
            continue;
        }
        res[at(t)].cost.weights += ggml_nbytes(t);
        drafts = drafts || layer_of(t->name) >= n_layer;
    }
    std::unordered_map<const ggml_tensor *, char> seen;
    for (int i = 0; i < (int) g.nodes.size(); ++i) {
        const ggml_tensor * t = g.nodes[i];
        for (const ggml_tensor * s : t->src) {
            const ggml_tensor * r = s ? root(s) : nullptr;
            if (!r || !r->buffer || layer_of(r->name) == NONE || g.top[i] == NONE) {
                continue;
            }
            if (strncmp(r->name, "blk.", 4) != 0) {  // a cache
                res[at(r)].cost.memory += seen[r]++ ? 0 : ggml_nbytes(r);
            } else if (t->op == GGML_OP_MUL_MAT_ID && s == t->src[0]) {  // only the experts that a token goes to
                res[at(r)].cost.reads += ggml_nbytes(s)*t->src[2]->ne[0]/s->ne[2];
            } else if (t->op != GGML_OP_GET_ROWS && !is_view_op(t->op)) {
                res[at(r)].cost.reads += ggml_nbytes(s);
            }
        }
    }
    if (drafts) {  // it is a layer like the last one
        res[n_layer].cost.memory = res[n_layer - 1].cost.memory;
    }
    return all;
}

//
// keeping one part of a graph
//

class llm_graph_input_blin : public llm_graph_input_i {
public:
    explicit llm_graph_input_blin(const llama_blin_io * io) : io(io) {}

    void set_input(const llama_ubatch * ubatch) override {
        GGML_ASSERT(io->x && ubatch->data && ubatch->data->batch_idxs.size() == ubatch->n_tokens);
        size_t off = 0;
        for (ggml_tensor * t : parts) {
            const size_t w = ggml_nelements(t)/ubatch->n_tokens;
            rows.resize(w*ubatch->n_tokens);
            for (uint32_t i = 0; i < ubatch->n_tokens; ++i) {
                memcpy(rows.data() + i*w, io->x + (size_t) ubatch->data->batch_idxs[i]*io->w_in + off, w*sizeof(float));
            }
            ggml_backend_tensor_set(t, rows.data(), 0, ggml_nbytes(t));
            off += w;
        }
    }

    bool can_reuse(const llm_graph_params &) override { return true; }  // the size of the micro-batch is checked before

    std::vector<ggml_tensor *> parts;

private:
    const llama_blin_io * io;
    std::vector<float> rows;
};

static bool same(const std::vector<llama_blin_part> & a, const std::vector<llama_blin_part> & b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin(), [](const auto & p, const auto & q) {
        return p.width == q.width && p.ids == q.ids && p.rank == q.rank && strcmp(p.name, q.name) == 0;
    });
}

static constexpr size_t MAX_PLANS = 16;  // one for each kind of batch: with or without words to answer, one conversation or more
static constexpr size_t N_LINKS   = 3 + GGML_MAX_SRC;

static void links_of(const ggml_tensor * t, const void ** p) {
    p[0] = t;
    p[1] = (const void *) (uintptr_t) t->op;
    p[2] = t->view_src;
    std::copy_n(t->src, GGML_MAX_SRC, p + 3);
}

static bool fits(const llama_blin_plan & plan, const ggml_cgraph * gf) {
    if (plan.links.size() != gf->n_nodes*N_LINKS) {
        return false;
    }
    const void * p[N_LINKS];
    for (int i = 0; i < gf->n_nodes; ++i) {
        links_of(gf->nodes[i], p);
        if (memcmp(p, plan.links.data() + i*N_LINKS, sizeof(p)) != 0) {
            return false;
        }
    }
    return true;
}

static std::array<ggml_tensor **, 5> results_of(llm_graph_result & res) {
    return {&res.t_logits, &res.t_embd, &res.t_embd_pooled, &res.t_embd_span, &res.t_h_nextn};
}

// What this machine must compute of a graph
static llama_blin_plan decide(const llm_graph_params & params, ggml_cgraph * gf, int l0, int l1) {
    llm_graph_result & res = *params.res;
    llama_blin_io & io = *params.cparams.blin_io;
    const int n_layer = params.model->hparams.n_layer();
    const bool first = l0 == 0, last = l1 == n_layer;

    const blin_graph g(gf, n_layer, params.ubatch.n_tokens);
    const int n = g.nodes.size();

    std::string why;
    const std::vector<int> before = first ? std::vector<int>() : g.cut(l0, why, io.known ? &io.before : nullptr);
    const std::vector<int> after  = last || !why.empty() ? std::vector<int>() : g.cut(l1, why, io.known ? &io.after : nullptr);
    std::vector<std::vector<int>> inside;
    for (size_t m = 0; m < io.marks.size() && why.empty(); ++m) {
        if (io.marks[m] <= l0 || io.marks[m] >= l1) {
            why = "a mark outside of these layers";
            break;
        }
        inside.push_back(g.cut(io.marks[m], why, io.known ? &io.crossed[m] : nullptr));
    }
    if (!why.empty()) {
        throw std::runtime_error("BLIN: this model cannot be cut there: " + why);
    }
    std::vector<char> given(n, 0), keep(n, 0);
    for (int i : before) {
        given[i] = 1;
    }

    // its side of the cut after it, its memory, and the answer if it holds the last layer
    llama_blin_plan plan;
    std::vector<int> stack;
    for (int i : after) {
        if (!given[i]) {  // what came in already is not sent on: whoever made it did
            plan.out.push_back(i);
            stack.push_back(i);
        }
    }
    std::vector<std::vector<int>> made(inside.size());
    for (size_t m = 0; m < inside.size(); ++m) {
        for (int i : inside[m]) {
            if (!given[i]) {
                made[m].push_back(i);
                stack.push_back(i);
            }
        }
        plan.marks.insert(plan.marks.end(), made[m].begin(), made[m].end());
    }
    for (int i = 0; i < n; ++i) {
        const bool writes = root(g.nodes[i])->buffer && !is_view_op(g.nodes[i]->op);
        if (!g.user[i].empty() && !writes) {
            continue;
        }
        const int il = g.top[i] == NONE ? n_layer : std::max(g.top[i], 0);
        if (il >= l0 && (last || il < l1)) {
            stack.push_back(i);
        }
    }
    while (!stack.empty()) {
        const int i = stack.back();
        stack.pop_back();
        if (keep[i] || given[i]) {
            continue;
        }
        keep[i] = 1;
        for (int s : g.src[i]) {
            if (given[s] == 1) {
                given[s] = 2;
                plan.in.push_back(s);
            }
            stack.push_back(s);
        }
    }
    std::sort(plan.in.begin(), plan.in.end());

    plan.links.resize(n*N_LINKS);
    std::unordered_map<const ggml_tensor *, int> of;  // a part that comes in, or a view of one -> which part
    std::unordered_map<const ggml_tensor *, char> kept;
    for (size_t k = 0; k < plan.in.size(); ++k) {
        of[g.nodes[plan.in[k]]] = k;
    }
    for (int i = 0; i < n; ++i) {
        const ggml_tensor * t = g.nodes[i];
        links_of(t, plan.links.data() + i*N_LINKS);
        kept[t] = keep[i];
        if (!keep[i]) {
            continue;
        }
        plan.keep.push_back(i);
        if (std::any_of(t->src, t->src + GGML_MAX_SRC, [&](const ggml_tensor * s) { return s && s == res.t_inp_tokens; }) && !first) {
            throw std::runtime_error(format("BLIN: layers %d to %d read the words themselves, and only the first machine knows them", l0, l1));
        }
        if (t->view_src) {
            const auto it = of.find(t->src[t->op == GGML_OP_CPY ? 1 : 0]);  // what it is a view of
            if (it != of.end() && root(g.nodes[plan.in[it->second]]) == t->view_src) {
                const int k = it->second;
                plan.views.push_back({i, k});
                of[t] = k;
            }
        }
    }
    const auto stays = [&](const ggml_tensor * t) {
        const auto it = kept.find(t);
        return it == kept.end() || it->second;
    };
    for (ggml_tensor ** t : results_of(res)) {
        plan.results.push_back(stays(*t));
    }
    for (const llm_graph_fused_node & f : res.fused_nodes) {
        plan.fused.push_back(stays(f.tensor));
    }

    const auto parts_of = [&](const std::vector<int> & some, const std::vector<int> & cut) {
        std::vector<llama_blin_part> parts;
        for (int i : some) {
            parts.push_back(part_of(g, i, std::find(cut.begin(), cut.end(), i) - cut.begin()));
        }
        return parts;
    };
    const auto in = parts_of(plan.in, before), out = parts_of(plan.out, after);
    std::vector<std::vector<llama_blin_part>> marked, crossed;
    for (size_t m = 0; m < inside.size(); ++m) {
        marked.push_back(parts_of(made[m], inside[m]));
        crossed.push_back(parts_of(inside[m], inside[m]));
    }
    bool as_known = same(io.in, in) && same(io.out, out) && io.marked.size() == marked.size();
    for (size_t m = 0; m < marked.size() && as_known; ++m) {
        as_known = same(io.marked[m], marked[m]);
    }
    if (io.learn) {
        io.in     = in;
        io.out    = out;
        io.before = parts_of(before, before);
        io.after  = parts_of(after,  after);
        io.marked  = marked;
        io.crossed = crossed;
        io.w_in    = 0;
        io.w_out   = 0;
        io.w_marks = 0;
        for (const auto & p : io.in)  { io.w_in  += p.width; }
        for (const auto & p : io.out) { io.w_out += p.width; }
        for (const auto & m : io.marked) {
            for (const auto & p : m)  { io.w_marks += io.wide(p.width); }
        }
        io.learn = false;
        io.known = true;
    } else if (io.known && !as_known) {
        const auto list = [](const std::vector<llama_blin_part> & parts) {
            std::string s;
            for (const auto & p : parts) {
                s += format(" %s:%d", p.name, p.width);
            }
            return s;
        };
        throw std::runtime_error(format("BLIN: %u tokens do not cross the cut like the others:%s >%s instead of%s >%s", params.ubatch.n_tokens,
                list(in).c_str(), list(out).c_str(), list(io.in).c_str(), list(io.out).c_str()));
    }
    return plan;
}

void llama_blin_cut(const llm_graph_params & params) {
    llm_graph_result & res = *params.res;
    llama_blin_io & io = *params.cparams.blin_io;
    const int n_layer = params.model->hparams.n_layer();
    const int l0 = std::max(0, params.cparams.blin_l0);
    const int l1 = params.cparams.blin_l1 < 0 ? n_layer : std::min(n_layer, params.cparams.blin_l1);

    ggml_cgraph * gf = res.get_gf();
    if (io.learn) {
        io.plans.clear();
    }
    size_t k = 0;
    while (k < io.plans.size() && !fits(io.plans[k], gf)) {
        ++k;
    }
    if (k == io.plans.size()) {
        k = k < MAX_PLANS ? k : io.used++ % MAX_PLANS;
        llama_blin_plan plan = decide(params, gf, l0, l1);
        io.plans.resize(std::max(io.plans.size(), k + 1));
        io.plans[k] = std::move(plan);
    }
    const llama_blin_plan & plan = io.plans[k];

    const std::vector<ggml_tensor *> nodes(gf->nodes, gf->nodes + gf->n_nodes);
    const std::vector<ggml_tensor *> leafs(gf->leafs, gf->leafs + gf->n_leafs);

    // the tensors that come in become inputs, and what is a view of them starts from there
    auto input = std::make_unique<llm_graph_input_blin>(&io);
    for (int i : plan.in) {
        input->parts.push_back(nodes[i]);
    }
    for (const auto & [i, part] : plan.views) {
        const ggml_tensor * from = input->parts[part];
        nodes[i]->view_src   = input->parts[part];
        nodes[i]->view_offs -= from->view_src ? from->view_offs : 0;
    }
    for (size_t j = 0; j < input->parts.size(); ++j) {
        ggml_tensor * t = input->parts[j];
        GGML_ASSERT(!io.known || ggml_nelements(t) == (int64_t) io.in[j].width*params.ubatch.n_tokens);
        t->op        = GGML_OP_NONE;
        t->view_src  = nullptr;
        t->view_offs = 0;
        t->flags     = GGML_TENSOR_FLAG_INPUT;
        memset(t->src, 0, sizeof(t->src));
        memset(t->op_params, 0, sizeof(t->op_params));
    }
    const auto stays = [](ggml_tensor * t) {  // a view has no memory of its own: what holds its numbers must stay too
        t->flags |= GGML_TENSOR_FLAG_OUTPUT;
        if (t->view_src) {
            t->view_src->flags |= GGML_TENSOR_FLAG_OUTPUT;
        }
        return t;
    };
    for (int i : plan.out) {
        res.blin_out.push_back(stays(nodes[i]));
    }
    std::map<int, ggml_tensor *> marked, whole;  // what is told of each token, and the numbers that it comes from
    for (int i : plan.marks) {
        marked[i] = nullptr;
    }

    // the same graph without the rest. The inputs all stay, their values are set whether they serve or not.
    ggml_graph_clear(gf);
    for (int i : plan.keep) {
        ggml_build_forward_order(gf, nodes[i]);
        const auto it = marked.find(i);
        if (it == marked.end()) {
            continue;
        }
        ggml_tensor * t = nodes[i];
        const int64_t n = params.ubatch.n_tokens, w = ggml_nelements(t)/n, sums = io.wide(w);
        if (io.sums) {
            t = whole[i] = stays(ggml_is_contiguous(t) ? t : ggml_cont(res.get_ctx(), t));
        }
        if (sums != w) {
            t = ggml_sum_rows(res.get_ctx(), ggml_reshape_3d(res.get_ctx(), t, w/sums, sums, n));
            ggml_build_forward_expand(gf, t);  // unlike the others, nothing says yet that these are to be computed
        }
        it->second = stays(t);
    }
    for (int i : plan.marks) {
        res.blin_out.push_back(marked[i]);
    }
    for (int i : io.sums ? plan.marks : std::vector<int>()) {
        res.blin_out.push_back(whole[i]);
    }
    for (ggml_tensor * t : leafs) {
        if (t->flags & GGML_TENSOR_FLAG_INPUT) {
            ggml_build_forward_order(gf, t);
        }
    }

    // forget what is gone
    const auto results = results_of(res);
    for (size_t j = 0; j < results.size(); ++j) {
        if (!plan.results[j]) {
            *results[j] = nullptr;
        }
    }
    size_t j = 0;
    res.fused_nodes.erase(std::remove_if(res.fused_nodes.begin(), res.fused_nodes.end(),
            [&](const llm_graph_fused_node &) { return !plan.fused[j++]; }), res.fused_nodes.end());

    if (!input->parts.empty()) {
        res.add_input(std::move(input));
    }
}

void llama_blin_check(ggml_cgraph * gf) {
    for (int i = 0; i < gf->n_nodes; ++i) {
        for (const ggml_tensor * s : gf->nodes[i]->src) {
            if (s && llama_blin_is_ghost(s)) {
                throw std::runtime_error(format("BLIN: these layers need %s, which is on another machine", s->name));
            }
        }
    }
}

void llama_blin_read(llama_blin_io & io, const std::vector<ggml_tensor *> & out, const llama_ubatch & ubatch) {
    std::vector<float> rows;
    size_t off = 0;
    const size_t n_marks = (out.size() - io.out.size())/(io.sums ? 2 : 1);
    for (size_t k = 0; k < out.size(); ++k) {
        const ggml_tensor * t = out[k];
        const bool marks = k >= io.out.size();
        off = k == io.out.size() || k == io.out.size() + n_marks ? 0 : off;
        const size_t w = ggml_nelements(t)/ubatch.n_tokens;
        if (k >= io.out.size() + n_marks) {  // a few rows: the others do not leave the device
            for (uint32_t i = 0; i < ubatch.n_tokens; ++i) {
                if (LLAMA_BLIN_TOLD(ubatch.pos[i])) {
                    std::vector<float> & row = io.told[ubatch.data->batch_idxs[i]];
                    row.resize(off + w);
                    ggml_backend_tensor_get(t, row.data() + off, i*w*sizeof(float), w*sizeof(float));
                }
            }
            off += w;
            continue;
        }
        rows.resize(w*ubatch.n_tokens);
        ggml_backend_tensor_get(t, rows.data(), 0, ggml_nbytes(t));
        for (uint32_t i = 0; i < ubatch.n_tokens; ++i) {
            memcpy((marks ? io.z.data() : io.y.data()) + (size_t) ubatch.data->batch_idxs[i]*(marks ? io.w_marks : io.w_out) + off, rows.data() + i*w, w*sizeof(float));
        }
        off += w;
    }
}
