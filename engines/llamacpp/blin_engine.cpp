#include "blin_engine.h"

#include "llama.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <string>
#include <thread>
#include <vector>

static const int N_BATCH = 512;
static const int MAX_OUT = 64;  // tokens of a pass whose logits are wanted: sizes the last shard's compute buffer

// What the engine remembers of a sequence
struct blin_seq {
    int end = 0;           // tokens in memory, refused drafts included
    int held = 0;          // the same, plus the filler that made its last pass as long as the others
    // last shard with a draft head. The head reads the token of position p with the hidden state of position p - 1.
    int h_pos = 0;         // position of the first row of h
    std::vector<float> h;  // hidden states of the last pass
    int read = 0;          // positions the head has read, proposals excluded
    int told = -1;         // the last token it read: chosen here, and the router may have chosen another
    int lag_pos = 0;       // tokens it has still to read, from this position: they wait for the next draft
    std::vector<int32_t> lag;
    std::vector<float> lag_h;
};

struct blin_engine {
    llama_model     * model = nullptr;
    llama_context   * ctx   = nullptr;
    llama_context   * mtp   = nullptr;  // the draft head, on the same weights
    llama_batch_ext * mtp_batch = nullptr;
    blin_info info = {};
    int n_ctx = 0, n_draft_vocab = 0;
    int n_state = 0;     // numbers of the state that the draft head continues from
    int l0 = 0, l1 = 0;  // the layers loaded; info has the ones it computes
    bool equal = false;  // sequences are only computed together at equal length

    std::vector<blin_seq> seqs;
    std::vector<std::vector<float>> out;  // results, one per job
    std::vector<std::vector<float>> hid;  // hidden states of the tokens of a job, for the draft head
    int w_marks = 0, w_told = 0;          // numbers told of each token at the marks, and of some tokens on top of their sums
    std::vector<std::vector<float>> seen, told;  // what crossed them, one per job; with sums, the numbers themselves of some tokens

    std::vector<int32_t> tok;
    std::vector<float> rows;
    std::vector<llama_pos> pos;
    std::vector<int32_t> n_seq_id;
    std::vector<llama_seq_id> sid;
    std::vector<llama_seq_id *> sidp;
    std::vector<int8_t> want;
};

// ---- choosing tokens ----

// Appends K ids then K logits, best first
static void top_k(const float * logits, int n, std::vector<float> & out) {
    int   id[BLIN_TOP_K];
    float top[BLIN_TOP_K];
    int m = 0;
    for (int i = 0; i < n; ++i) {
        const float v = logits[i];
        if (m == BLIN_TOP_K && !(v > top[BLIN_TOP_K - 1])) continue;
        int j = m < BLIN_TOP_K ? m++ : BLIN_TOP_K - 1;
        for (; j > 0 && top[j - 1] < v; --j) {
            top[j] = top[j - 1];
            id[j]  = id[j - 1];
        }
        top[j] = v;
        id[j]  = i;
    }
    for (int i = 0; i < BLIN_TOP_K; ++i) out.push_back((float) id[i]);  // ids < 2^24 are exact in float32
    for (int i = 0; i < BLIN_TOP_K; ++i) out.push_back(top[i]);
}

static uint64_t mix(uint64_t x) {  // splitmix64
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

// The token a request takes at a position, same function in blin/router.py (choose). With a temperature, the noise
// comes from the seed, the position and the token id alone (Gumbel-max sampling): the answer is the same whoever draws
// it and however many tokens a pass checks, and a draft drawn with the same noise is right more often.
static int choose(const float * cand, float temperature, uint64_t seed, int pos) {
    if (temperature <= 0) return (int) cand[0];
    const uint64_t at = mix(seed ^ mix((uint64_t) pos));
    int best = 0;
    double top = -INFINITY;
    for (int i = 0; i < BLIN_TOP_K; ++i) {
        const double u = ((double) (mix(at ^ (uint64_t) cand[i]) >> 11) + 0.5) / 9007199254740992.0;
        const double v = (double) cand[BLIN_TOP_K + i] / temperature - std::log(-std::log(u));
        if (v > top) {
            top  = v;
            best = (int) cand[i];
        }
    }
    return best;
}

// ---- opening ----

static int copy_parts(const std::vector<llama_blin_part> & from, blin_part * parts, int cap) {
    for (int i = 0; i < std::min((int) from.size(), cap); ++i) {
        snprintf(parts[i].name, sizeof parts[i].name, "%s", from[i].name);
        parts[i].width = from[i].width;
        parts[i].ids   = from[i].ids;
    }
    return (int) from.size();
}

int blin_parts(const blin_engine * e, int gives, blin_part * parts, int cap) {
    std::vector<llama_blin_part> all(llama_blin_parts(e->ctx, gives != 0, nullptr, 0));
    llama_blin_parts(e->ctx, gives != 0, all.data(), (int) all.size());
    return copy_parts(all, parts, cap);
}

int blin_layer(blin_engine * e, int layer, blin_cost * cost, blin_part * before, int cap) {
    const llama_blin_layer c = llama_blin_cost(e->ctx, layer);
    if (cost) *cost = {c.weights, c.memory, c.reads};
    std::vector<llama_blin_part> all(llama_blin_crossing(e->ctx, layer, nullptr, 0));
    llama_blin_crossing(e->ctx, layer, all.data(), (int) all.size());
    return copy_parts(all, before, cap);
}

// What a shard is, once its layers are chosen
static void describe(blin_engine * e, int l0, int l1) {
    blin_info & f = e->info;
    f.l0     = l0;
    f.l1     = l1;
    f.first  = l0 <= 0;
    f.last   = l1 >= f.n_layer;
    f.drafts = f.last && e->mtp;
    f.w_in   = f.w_out = 0;
    std::vector<blin_part> parts(64);
    for (int gives = 0; gives < 2; ++gives) {
        parts.resize(std::max((int) parts.size(), blin_parts(e, gives, nullptr, 0)));
        const int n = blin_parts(e, gives, parts.data(), (int) parts.size());
        for (int i = 0; i < n; ++i) (gives ? f.w_out : f.w_in) += parts[i].width;
    }
}

int blin_mark(const blin_engine * e, int i, blin_part * parts, int cap) {
    std::vector<llama_blin_part> all(llama_blin_marked(e->ctx, i, nullptr, 0));
    llama_blin_marked(e->ctx, i, all.data(), (int) all.size());
    return copy_parts(all, parts, cap);
}

int blin_marks(blin_engine * e, const int * layers, int n, int sums) {
    e->w_marks = e->w_told = 0;
    if (!llama_blin_set_marks(e->ctx, layers, n, sums)) return 0;
    std::vector<blin_part> parts(256);
    for (int i = 0; i < n; ++i) {
        const int k = blin_mark(e, i, parts.data(), (int) parts.size());
        for (int j = 0; j < k; ++j) e->w_marks += sums && parts[j].width % sums == 0 ? sums : parts[j].width;
        for (int j = 0; j < k && sums; ++j) e->w_told += parts[j].width;
    }
    return 1;
}

// The cards that llama.cpp would compute on: the ones with their own memory, or else the one that shares the machine's
static std::vector<ggml_backend_dev_t> cards() {
    std::vector<ggml_backend_dev_t> own, shared;
    for (size_t i = 0; i < ggml_backend_dev_count(); ++i) {
        ggml_backend_dev_t dev = ggml_backend_dev_get(i);
        if (ggml_backend_dev_type(dev) == GGML_BACKEND_DEVICE_TYPE_GPU) own.push_back(dev);
        if (ggml_backend_dev_type(dev) == GGML_BACKEND_DEVICE_TYPE_IGPU && shared.empty()) shared.push_back(dev);
    }
    return own.empty() ? shared : own;
}

int blin_cards(blin_card * out, int max) {
    const auto devs = cards();
    for (int i = 0; i < std::min((int) devs.size(), max); ++i) {
        size_t free = 0, total = 0;
        ggml_backend_dev_memory(devs[i], &free, &total);
        const char * kind = ggml_backend_reg_name(ggml_backend_dev_backend_reg(devs[i]));
        out[i] = {ggml_backend_dev_description(devs[i]), kind, (int64_t) free,
                  ggml_backend_dev_type(devs[i]) == GGML_BACKEND_DEVICE_TYPE_IGPU || !strcmp(kind, "MTL")};
    }
    return (int) devs.size();
}

blin_engine * blin_open(const char * gguf, int l0, int l1, int n_ctx, int n_gpu_layers, int threads, int n_seq, int use_mmap,
                        int draft_vocab) {
    if (threads <= 0) {
        threads = (int) std::thread::hardware_concurrency();
    }
    static const bool once = (llama_backend_init(), true);
    (void) once;
    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers     = n_gpu_layers;
    mp.load_mtp         = draft_vocab >= 0;  // the loader skips it on a shard without the last layer, below
    mp.blin_l0          = l0;
    mp.blin_l1          = l1;
    mp.blin_draft_vocab = std::max(draft_vocab, 0);
    mp.blin_cpu         = n_gpu_layers == 0;
    if (!use_mmap && n_gpu_layers != 0) {  // on the CPU the draft head reads words in the mapped file: not in the packed head
        mp.load_mode = LLAMA_LOAD_MODE_NONE;
    }
    ggml_backend_dev_t only[2] = {};
    if (const char * card = getenv("BLIN_CARD"); card && n_gpu_layers != 0) {
        const auto devs = cards();
        const int i = atoi(card);
        if (i < 0 || i >= (int) devs.size()) {
            fprintf(stderr, "blin-engine: no graphics card %s, this machine has %d\n", card, (int) devs.size());
            return nullptr;
        }
        only[0] = devs[i];
        mp.devices = only;
    }
    llama_model * model = llama_model_load_from_file(gguf, mp);
    if (!model) {
        fprintf(stderr, "blin-engine: cannot load %s\n", gguf);
        return nullptr;
    }

    auto * e = new blin_engine();
    e->model = model;
    blin_info & f = e->info;
    f.n_layer = llama_model_n_layer(model);
    f.n_embd  = llama_model_n_embd(model);
    f.n_vocab = llama_vocab_n_tokens(llama_model_get_vocab(model));
    e->l0      = l0;
    e->l1      = l1 < 0 ? f.n_layer : std::min(l1, f.n_layer);
    e->n_state = llama_model_n_embd_out(model);

    llama_context_params cp = llama_context_default_params();
    cp.n_ctx           = n_ctx + n_seq * BLIN_MAX_DRAFT;  // room for the filler of short jobs
    cp.n_batch         = N_BATCH;
    cp.n_ubatch        = N_BATCH;
    cp.n_outputs_max   = std::max(MAX_OUT, n_seq);  // logits for all 512 tokens would take 485 MiB (248k vocabulary)
    cp.n_seq_max       = n_seq;
    // Sequences share one pool of cells. DeepSeek V4 keeps a cache for each of them, as long as the context: each gets its part
    char arch[64] = "";
    llama_model_meta_val_str(model, "general.architecture", arch, sizeof arch);
    cp.kv_unified      = strncmp(arch, "deepseek4", 9) != 0;
    cp.n_rs_seq        = BLIN_MAX_DRAFT;
    cp.n_threads       = threads;
    cp.n_threads_batch = threads;
    cp.pooling_type    = LLAMA_POOLING_TYPE_NONE;
    cp.op_offload      = n_gpu_layers != 0;  // or the graphics card takes the big batches of a shard on the CPU
    e->ctx = llama_init_from_model(model, cp);
    if (!e->ctx || !llama_get_memory(e->ctx)) {
        fprintf(stderr, "blin-engine: %s\n", e->ctx ? "this model writes all its words at once" : "cannot create context");
        blin_close(e);
        return nullptr;
    }
    // Attention caches take back as many tokens as wanted; a recurrent state only if llama.cpp keeps the ones before it
    const bool recurrent = llama_model_is_recurrent(model) || llama_model_is_hybrid(model);
    f.max_draft = llama_n_rs_seq(e->ctx) || recurrent ? (int) llama_n_rs_seq(e->ctx) : BLIN_MAX_DRAFT;
    e->equal    = llama_n_rs_seq(e->ctx) || recurrent;

    if (e->l1 >= f.n_layer && draft_vocab >= 0) {
        llama_context_params cd = cp;
        cd.ctx_type      = LLAMA_CONTEXT_TYPE_MTP;
        cd.ctx_other     = e->ctx;
        cd.n_rs_seq      = 0;
        cd.n_outputs_max = n_seq;
        e->mtp = llama_init_from_model(model, cd);  // NULL if the file has no draft head: the shard works without
    }
    if (e->mtp) {
        llama_set_embeddings_nextn(e->ctx, true, false);  // the state of every token, that the draft head continues from
        llama_set_embeddings_nextn(e->mtp, true, true);
        e->mtp_batch = llama_batch_ext_init(e->mtp);
        e->n_draft_vocab = draft_vocab > 0 ? std::min(draft_vocab, f.n_vocab) : f.n_vocab;
    }
    e->n_ctx = cp.kv_unified ? n_ctx : n_ctx / n_seq;
    e->seqs.resize(n_seq);
    describe(e, e->l0, e->l1);
    fprintf(stderr, "blin-engine: layers [%d, %d) of %d, takes %d numbers per token, gives %d, drafts %d, threads %d\n",
            f.l0, f.l1, f.n_layer, f.w_in, f.w_out, f.drafts, threads);
    return e;
}

void blin_close(blin_engine * e) {
    if (!e) return;
    if (e->mtp_batch) llama_batch_ext_free(e->mtp_batch);
    if (e->mtp) llama_free(e->mtp);
    if (e->ctx) llama_free(e->ctx);
    if (e->model) llama_model_free(e->model);
    delete e;
}

blin_info blin_get_info(const blin_engine * e) { return e->info; }

// ---- sequences ----

static void forget(blin_engine * e, int s) {
    llama_memory_seq_rm(llama_get_memory(e->ctx), s, -1, -1);
    if (e->mtp) llama_memory_seq_rm(llama_get_memory(e->mtp), s, -1, -1);
    e->seqs[s] = blin_seq();
}

static const char * go_to(blin_engine * e, int s, int p) {
    blin_seq & q = e->seqs[s];
    if (p == 0) {
        forget(e, s);
    } else if (p > q.end) {
        return "a gap: the sequence does not hold the tokens before this position";
    } else if (p < q.held) {
        if (!llama_memory_seq_rm(llama_get_memory(e->ctx), s, p, -1)) return "cannot go back that far";
        q.end = q.held = p;
    }
    return nullptr;
}

int blin_layers(blin_engine * e, int l0, int l1) {
    const blin_info & f = e->info;
    const bool plans = e->l0 == e->l1;
    if (l1 < 0) l1 = f.n_layer;
    if (l0 >= l1 || l0 < 0 || l1 > f.n_layer || (!plans && (l0 < e->l0 || l1 > e->l1))) return 0;
    for (int s = 0; s < (int) e->seqs.size(); ++s) forget(e, s);
    if (l0 == f.l0 && l1 == f.l1) return 1;
    e->w_marks = e->w_told = 0;
    if (!llama_blin_set_layers(e->ctx, l0, l1)) return 0;
    describe(e, l0, l1);
    return 1;
}

int blin_trim(blin_engine * e, int seq, int p) {
    if (seq < 0 || seq >= (int) e->seqs.size()) return 0;
    if (p < 0) p = 0;
    return p >= e->seqs[seq].end || go_to(e, seq, p) == nullptr;
}

// ---- the draft head ----

// Tells the head the tokens of a job that were kept; it reads them with the next draft
static void remember(blin_engine * e, const blin_job & b, int kept, const std::vector<float> & h) {
    const int d = e->n_state;
    blin_seq & q = e->seqs[b.seq];
    if (b.pos < q.read - 1 || (b.pos == q.read - 1 && b.tok[0] != q.told)) q.read = b.pos;
    if (q.lag_pos + (int) q.lag.size() > b.pos) {
        q.lag.resize(std::max(0, b.pos - q.lag_pos));
        q.lag_h.resize(q.lag.size() * d);
    }
    for (int i = 0; i < kept; ++i) {
        const int p = b.pos + i;
        if (p < q.read || p == 0) continue;  // the first token has no hidden state before it
        const float * row = nullptr;
        if (i > 0) row = h.data() + (size_t) (i - 1) * d;
        else if (p - 1 >= q.h_pos && p - 1 < q.h_pos + (int) (q.h.size() / d)) row = q.h.data() + (size_t) (p - 1 - q.h_pos) * d;
        if (!row || q.lag_pos + (int) q.lag.size() != p) {  // nothing to continue: the head reads on from here
            q.lag.clear();
            q.lag_h.clear();
            q.lag_pos = p;
            if (!row) {
                q.lag_pos = p + 1;
                continue;
            }
        }
        q.lag.push_back(b.tok[i]);
        q.lag_h.insert(q.lag_h.end(), row, row + d);
    }
    const int keep = std::min(b.n, BLIN_MAX_DRAFT + 1);
    q.h_pos = b.pos + b.n - keep;
    q.h.assign(h.end() - (size_t) keep * d, h.end());
}

static int mtp_add(blin_engine * e, int s, int p, int32_t id, const float * h, bool out) {
    const int i = llama_batch_ext_add_token(e->mtp_batch, s, id);
    if (i < 0) return i;
    const llama_pos at = p;
    llama_batch_ext_set_pos(e->mtp_batch, i, &at);
    llama_batch_ext_set_embd_state(e->mtp_batch, i, {h, 1, (size_t) e->n_state});
    llama_batch_ext_set_output_logits(e->mtp_batch, i, out);
    return i;
}

static bool mtp_run(blin_engine * e) {
    const bool ok = llama_process(e->mtp, LLAMA_PROCESS_TYPE_DECODE, e->mtp_batch) == 0;
    llama_batch_ext_clear(e->mtp_batch);
    return ok;
}

// Clears what the head's memory holds beyond the tokens it has really read, and returns where it reads on
static void mtp_rewind(blin_engine * e, int s) {
    blin_seq & q = e->seqs[s];
    llama_memory_t mem = llama_get_memory(e->mtp);
    if (q.lag.empty()) return;
    if (q.lag_pos != q.read) {  // a hole: what comes before it is of no use to the positions after
        llama_memory_seq_rm(mem, s, -1, -1);
        q.read = q.lag_pos;
    } else {
        llama_memory_seq_rm(mem, s, q.read, -1);
    }
}

// The head reads the first n tokens that wait, without proposing anything
static bool mtp_read(blin_engine * e, int s, int n) {
    blin_seq & q = e->seqs[s];
    mtp_rewind(e, s);
    const int d = e->n_state;
    for (int i = 0; i < n; i += N_BATCH) {
        const int m = std::min(N_BATCH, n - i);
        for (int j = i; j < i + m; ++j) mtp_add(e, s, q.lag_pos + j, q.lag[j], q.lag_h.data() + (size_t) j * d, false);
        if (!mtp_run(e)) return false;
    }
    const int told = q.lag[n - 1];
    q.lag.erase(q.lag.begin(), q.lag.begin() + n);
    q.lag_h.erase(q.lag_h.begin(), q.lag_h.begin() + (size_t) n * d);
    q.read = q.lag_pos = q.lag_pos + n;
    q.told = told;
    return true;
}

struct blin_draft {
    int job, pos, idx;  // pos: position of the token the head read last
    double p;           // chance that every proposal so far is right
    std::vector<float> got;
};

// Proposes tokens after the one each job has just chosen, all jobs together
static void propose(blin_engine * e, blin_job * jobs, std::vector<blin_draft> & drafts, const std::vector<int> & chosen) {
    const int d = e->n_state;
    std::vector<float> cand, next;
    for (size_t from = 0; from < drafts.size();) {
        // as many sequences as one batch holds, the tokens that wait included
        size_t to = from;
        int m = 0;
        for (; to < drafts.size(); ++to) {
            const int s = jobs[drafts[to].job].seq;
            blin_seq & q = e->seqs[s];
            if ((int) q.lag.size() > 64 && !mtp_read(e, s, (int) q.lag.size())) return;
            if (m + (int) q.lag.size() + 1 > N_BATCH) break;
            m += (int) q.lag.size() + 1;
        }
        std::vector<blin_draft *> on;
        for (size_t i = from; i < to; ++i) {
            blin_draft & t = drafts[i];
            const blin_job & b = jobs[t.job];
            blin_seq & q = e->seqs[b.seq];
            // the chosen token, with the hidden state it came from
            q.lag.push_back(chosen[i]);
            const float * h = e->hid[t.job].data() + (size_t) (t.pos - 1 - b.pos) * d;
            if (q.lag.size() == 1) q.lag_pos = t.pos;
            q.lag_h.insert(q.lag_h.end(), h, h + d);
            mtp_rewind(e, b.seq);
            const int n = (int) q.lag.size();
            for (int j = 0; j < n; ++j) t.idx = mtp_add(e, b.seq, q.lag_pos + j, q.lag[j], q.lag_h.data() + (size_t) j * d, j == n - 1);
            on.push_back(&t);
        }
        for (bool first = true; !on.empty(); first = false) {
            if (!mtp_run(e)) return;
            if (first) {
                for (blin_draft * t : on) {
                    blin_seq & q = e->seqs[jobs[t->job].seq];
                    q.read = q.lag_pos = t->pos + 1;
                    q.told = q.lag.back();
                    q.lag.clear();
                    q.lag_h.clear();
                }
            }
            std::vector<blin_draft *> more;
            std::vector<int32_t> ids;
            next.clear();
            for (blin_draft * t : on) {
                const blin_job & b = jobs[t->job];
                cand.clear();
                const float * l = llama_get_logits_ith(e->mtp, t->idx);
                top_k(l, e->n_draft_vocab, cand);
                const int id = choose(cand.data(), b.temperature, b.seed, t->pos + 1);
                const float best = cand[BLIN_TOP_K];
                double sum = 0.0;  // softmax; a token 16 below the best counts for less than 1e-7 of it
                for (int i = 0; i < e->n_draft_vocab; ++i) {
                    if (l[i] > best - 16.0f) sum += std::exp((double) (l[i] - best));
                }
                const double p = std::exp((double) (l[id] - best)) / sum;
                t->p *= p;
                if (t->p < b.min_p) continue;
                t->got.push_back((float) id);
                t->got.push_back((float) p);
                if ((int) t->got.size() / 2 >= b.draft || blin_is_end(e, id)) continue;
                const float * h = llama_get_embeddings_nextn_ith(e->mtp, t->idx);
                next.insert(next.end(), h, h + d);
                ids.push_back(id);
                t->pos += 1;
                more.push_back(t);
            }
            double worth = 0.0, step = 0.0, checks = 0.0;
            for (const blin_draft * t : more) {
                worth += t->p;
                step  += jobs[t->job].step / more.size();
            }
            for (size_t i = from; i < to; ++i) checks += jobs[drafts[i].job].min_p;  // their next pass lasts as long as the longest
            if (step > 0.0 && worth < step + checks) break;
            for (size_t i = 0; i < more.size(); ++i) {
                more[i]->idx = mtp_add(e, jobs[more[i]->job].seq, more[i]->pos, ids[i], next.data() + i * d, true);
            }
            on = more;
        }
        from = to;
    }
}

// ---- a pass ----

struct blin_slice {
    int job, from, n, fill, at;  // tokens [from, from + n) of the job and `fill` more to make it longer, at `at` in the batch
};

static const char * check_job(const blin_engine * e, const blin_job & b) {
    const blin_info & f = e->info;
    if (e->l0 == e->l1)                                  return "this shard holds no layer";
    if (b.n <= 0 || b.pos < 0 || b.pos + b.n > e->n_ctx) return "bad token count";
    if (b.seq < 0 || b.seq >= (int) e->seqs.size())      return "bad sequence";
    if (!b.out || !strchr("hlaks", b.out) || (b.out == 'h') == (bool) f.last)
        return "the last shard returns logits (l, a, k, s), the others hidden states (h)";
    if (f.first ? !b.tok : !b.emb)                       return "the first shard takes token ids, the others hidden states";
    if (b.out == 's' && (!b.tok || b.check < -1 || b.check >= b.n || b.check > f.max_draft || (b.draft > 0 && !f.drafts)))
        return "bad speculation";
    return nullptr;
}

void blin_run(blin_engine * e, blin_job * jobs, int n_jobs) {
    const blin_info & f = e->info;
    e->out.resize(std::max((size_t) n_jobs, e->out.size()));
    e->hid.resize(e->out.size());
    e->seen.resize(e->out.size());
    e->told.resize(e->out.size());
    std::vector<char> seen(e->seqs.size(), 0);
    for (int j = 0; j < n_jobs; ++j) {
        blin_job & b = jobs[j];
        e->out[j].clear();
        e->hid[j].clear();
        b.error = check_job(e, b);
        if (!b.error && seen[b.seq]++) b.error = "a sequence can only be once in a pass";
        if (!b.error) b.error = go_to(e, b.seq, b.pos);
        e->seen[j].clear();
        e->told[j].clear();
    }

    // Sequences of one length are computed together. llama.cpp would cut the others in several batches, and could then
    // take back the tokens of the last one only: filler makes the short jobs equal, and is taken back by the next pass.
    int longest = 0;
    for (int j = 0; j < n_jobs && e->equal; ++j) {
        if (!jobs[j].error && jobs[j].n <= f.max_draft + 1) longest = std::max(longest, jobs[j].n);
    }

    std::vector<blin_slice> pieces;
    int m = 0, n_out = 0;
    const auto first_out = [&](const blin_job & b) {  // the logits of the tokens from here on are wanted
        switch (b.out) {
            case 'a': return 0;
            case 's': return b.n - 1 - b.check;
            case 'h': return b.n;
            default:  return b.n - 1;
        }
    };
    const auto flush = [&]() {
        if (!m) return;
        e->pos.resize(m);
        e->n_seq_id.assign(m, 1);
        e->sid.resize(m);
        e->sidp.resize(m);
        e->want.resize(m);
        e->tok.assign(m, 0);
        e->rows.resize((size_t) m * f.w_in);
        for (const auto & p : pieces) {
            const blin_job & b = jobs[p.job];
            for (int i = 0; i < p.n + p.fill; ++i) {
                e->pos[p.at + i]  = b.pos + p.from + i;
                e->sid[p.at + i]  = b.seq;
                e->sidp[p.at + i] = &e->sid[p.at + i];
                e->want[p.at + i] = i < p.n && p.from + i >= first_out(b);
                const int from = p.from + std::min(i, p.n - 1);  // the filler repeats the last token
                if (f.first) e->tok[p.at + i] = b.tok[from];
                else std::copy_n(b.emb + (size_t) from * f.w_in, f.w_in, e->rows.begin() + (size_t) (p.at + i) * f.w_in);
            }
        }
        llama_batch batch = {};
        batch.n_tokens = m;
        batch.token    = e->tok.data();
        batch.pos      = e->pos.data();
        batch.n_seq_id = e->n_seq_id.data();
        batch.seq_id   = e->sidp.data();
        batch.logits   = e->want.data();
        llama_blin_set_input(e->ctx, e->rows.data());
        const bool ok = llama_decode(e->ctx, batch) == 0;
        for (const auto & p : pieces) {
            blin_job & b = jobs[p.job];
            if (!ok) {
                b.error = "llama_decode failed (context full?)";
                forget(e, b.seq);
                continue;
            }
            e->seqs[b.seq].end  = b.pos + p.from + p.n;
            e->seqs[b.seq].held = e->seqs[b.seq].end + p.fill;
            const auto copy = [&](const float * rows, int width, std::vector<float> & to) {
                to.insert(to.end(), rows + (size_t) p.at * width, rows + (size_t) (p.at + p.n) * width);
            };
            if (!f.last)                       copy(llama_blin_get_output(e->ctx), f.w_out, e->out[p.job]);
            else if (b.out == 's' && e->mtp)   copy(llama_get_embeddings_nextn(e->ctx), e->n_state, e->hid[p.job]);
            if (e->w_marks) copy(llama_blin_get_marks(e->ctx), e->w_marks, e->seen[p.job]);
            for (int i = 0; i < p.n && e->w_told; ++i) {
                const float * row = llama_blin_get_told(e->ctx, p.at + i);
                if (row) e->told[p.job].insert(e->told[p.job].end(), row, row + e->w_told);
            }
            for (int i = 0; i < p.n; ++i) {
                if (!e->want[p.at + i]) continue;
                const float * l = llama_get_logits_ith(e->ctx, p.at + i);
                if (b.out == 'l' || b.out == 'a') e->out[p.job].insert(e->out[p.job].end(), l, l + f.n_vocab);
                else                              top_k(l, f.n_vocab, e->out[p.job]);
            }
        }
        pieces.clear();
        m = n_out = 0;
    };
    std::vector<int> order(n_jobs);  // by sequence: llama.cpp only computes together the ones that come in the order of their numbers
    std::iota(order.begin(), order.end(), 0);
    std::sort(order.begin(), order.end(), [&](int i, int j) { return jobs[i].seq < jobs[j].seq; });
    for (int j : order) {
        const blin_job & b = jobs[j];
        if (b.error) continue;
        const int cap = b.out == 'a' ? std::min(N_BATCH, MAX_OUT) : N_BATCH;
        for (int i = 0; i < b.n && !b.error;) {
            const int take = std::min(b.n - i, cap);
            const int outs = std::max(0, i + take - std::max(i, first_out(b)));
            const int fill = b.n <= f.max_draft + 1 ? std::max(longest - b.n, 0) : 0;
            // a short job stays in one piece: only the tokens of one decode can be taken back
            if (m + take + fill > N_BATCH || n_out + outs > MAX_OUT) {
                flush();
                if (b.error) break;
            }
            pieces.push_back({j, i, take, fill, m});
            m += take + fill;
            n_out += outs;
            i += take;
        }
    }
    flush();

    // Speculation: which drafts were right, and what comes next
    std::vector<blin_draft> drafts;
    std::vector<int> chosen;
    const int row = 2 * BLIN_TOP_K;
    for (int j = 0; j < n_jobs; ++j) {
        blin_job & b = jobs[j];
        if (b.error || b.out != 's') continue;
        std::vector<float> & y = e->out[j];
        int kept = 0, id = -1;
        if (b.check >= 0) {
            const int first = b.n - 1 - b.check;
            for (;; ++kept) {
                id = choose(y.data() + (size_t) kept * row, b.temperature, b.seed, b.pos + first + kept + 1);
                if (kept == b.check || id != b.tok[first + kept + 1]) break;
            }
            y.resize((size_t) (kept + 1) * row);
        }
        const int n_kept = b.n - std::max(b.check, 0) + kept;
        if (e->mtp) {
            remember(e, b, n_kept, e->hid[j]);
            if (b.check < 0 && (int) e->seqs[b.seq].lag.size() > 64) mtp_read(e, b.seq, (int) e->seqs[b.seq].lag.size());
        }
        y.insert(y.begin(), {(float) kept, 0.0f});
        if (b.check >= 0 && b.draft > 0 && !blin_is_end(e, id)) {
            drafts.push_back({j, b.pos + n_kept, -1, 1.0, {}});
            chosen.push_back(id);
        }
    }
    if (!drafts.empty()) propose(e, jobs, drafts, chosen);
    for (const blin_draft & t : drafts) {
        std::vector<float> & y = e->out[t.job];
        y[1] = (float) (t.got.size() / 2);
        y.insert(y.end(), t.got.begin(), t.got.end());
    }
    for (int j = 0; j < n_jobs; ++j) {
        e->seen[j].insert(e->seen[j].end(), e->told[j].begin(), e->told[j].end());
        jobs[j].y   = jobs[j].error ? nullptr : e->out[j].data();
        jobs[j].n_y = jobs[j].error ? 0 : e->out[j].size();
        jobs[j].marks   = e->seen[j].data();
        jobs[j].n_marks = jobs[j].error ? 0 : e->seen[j].size();
    }
}

// ---- text ----

int blin_tokenize(const blin_engine * e, const char * text, int len, int32_t * out, int cap) {
    return llama_tokenize(llama_model_get_vocab(e->model), text, len, out, cap, false, true);
}

int blin_piece(const blin_engine * e, int32_t token, char * out, int cap) {
    return llama_token_to_piece(llama_model_get_vocab(e->model), token, out, cap, 0, true);
}

int blin_start(const blin_engine * e) {
    const llama_vocab * vocab = llama_model_get_vocab(e->model);
    return llama_vocab_get_add_bos(vocab) ? llama_vocab_bos(vocab) : -1;
}

int blin_is_end(const blin_engine * e, int32_t token) {
    return llama_vocab_is_eog(llama_model_get_vocab(e->model), token);
}
