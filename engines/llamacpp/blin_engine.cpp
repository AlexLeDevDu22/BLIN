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

struct blin_engine {
    llama_model   * model = nullptr;
    llama_context * ctx   = nullptr;
    blin_info info = {};
    int n_ctx = 0, n_seq = 0, n_batch = 0, n_pos = 1;

    std::vector<float> out;
    std::vector<llama_pos> pos;
    std::vector<int32_t> n_seq_id;
    std::vector<llama_seq_id> sid;
    std::vector<llama_seq_id *> sidp;
    std::vector<int8_t> want;
};

static void top_k(const float * logits, int n_vocab, std::vector<float> & out) {
    std::vector<int> idx(n_vocab);
    std::iota(idx.begin(), idx.end(), 0);
    std::partial_sort(idx.begin(), idx.begin() + BLIN_TOP_K, idx.end(), [&](int a, int b) { return logits[a] > logits[b]; });
    const float mx = logits[idx[0]];
    double sum = 0.0;
    for (int i = 0; i < n_vocab; ++i) {
        sum += std::exp((double) logits[i] - mx);
    }
    for (int i = 0; i < BLIN_TOP_K; ++i) out.push_back((float) idx[i]);  // ids < 2^24 are exact in float32
    for (int i = 0; i < BLIN_TOP_K; ++i) out.push_back(logits[idx[i]]);
    out.push_back(mx + (float) std::log(sum));
}

blin_engine * blin_open(const char * gguf, int l0, int l1, int n_ctx, int n_gpu_layers, int threads, int n_seq, int use_mmap) {
    if (threads <= 0) {
        threads = (int) std::thread::hardware_concurrency();
    }
    // read by the patched Qwen3.5 loader: only these layers get loaded, cached and computed
    setenv("BLIN_LAYER_START", std::to_string(l0).c_str(), 1);
    setenv("BLIN_LAYER_END", std::to_string(l1).c_str(), 1);

    static const bool once = (llama_backend_init(), true);
    (void) once;
    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = n_gpu_layers;
    if (!use_mmap) {
        mp.load_mode = LLAMA_LOAD_MODE_NONE;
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
    f.l0      = l0;
    f.l1      = l1 < 0 ? f.n_layer : std::min(l1, f.n_layer);
    f.first   = l0 <= 0;
    f.last    = f.l1 >= f.n_layer;
    const llama_rope_type rope = llama_model_rope_type(model);
    // M-RoPE takes 4 position sections per vector input; a text token sits at [p, p, p, 0]
    e->n_pos = (rope == LLAMA_ROPE_TYPE_MROPE || rope == LLAMA_ROPE_TYPE_IMROPE) ? 4 : 1;

    llama_context_params cp = llama_context_default_params();
    cp.n_ctx           = n_ctx;
    cp.n_batch         = 512;
    // The last shard's compute buffer holds logits for a whole micro-batch: n_vocab x n_ubatch floats,
    // 485 MiB at 512 for a 248k vocabulary. Usually only the last token's logits are needed.
    cp.n_ubatch        = f.last ? 64 : 512;
    cp.n_seq_max       = n_seq;
    cp.n_threads       = threads;
    cp.n_threads_batch = threads;
    cp.embeddings      = !f.last;  // a non-last shard outputs the hidden state of every token
    cp.pooling_type    = LLAMA_POOLING_TYPE_NONE;
    e->ctx = llama_init_from_model(model, cp);
    if (!e->ctx) {
        fprintf(stderr, "blin-engine: cannot create context\n");
        blin_close(e);
        return nullptr;
    }
    e->n_ctx = n_ctx;
    e->n_seq = n_seq;
    e->n_batch = (int) cp.n_batch;
    fprintf(stderr, "blin-engine: layers [%d, %d) of %d, n_embd %d, first %d, last %d, threads %d\n",
            f.l0, f.l1, f.n_layer, f.n_embd, f.first, f.last, threads);
    return e;
}

void blin_close(blin_engine * e) {
    if (!e) return;
    if (e->ctx) llama_free(e->ctx);
    if (e->model) llama_model_free(e->model);
    delete e;
}

blin_info blin_get_info(const blin_engine * e) { return e->info; }

int blin_trim(blin_engine * e, int seq, int p) {
    if (seq < 0 || seq >= e->n_seq) return 0;
    return llama_memory_seq_rm(llama_get_memory(e->ctx), seq, p < 0 ? -1 : p, -1);
}

const char * blin_forward(blin_engine * e, int s, int p0, int n, const int32_t * tok, const float * emb, char o,
                          const float ** result, size_t * n_result) {
    const blin_info & f = e->info;
    if (n <= 0 || n > e->n_ctx)                         return "bad token count";
    if (s < 0 || s >= e->n_seq)                         return "bad sequence";
    if ((tok != nullptr) != (bool) f.first)             return "the first shard takes token ids, the others hidden states";
    if ((o == 'h') == (bool) f.last || !o || !strchr("hlak", o))
        return "the last shard returns logits (l, a, k), the others hidden states (h)";

    const bool tokens_in = tok != nullptr;
    e->out.clear();
    for (int i0 = 0; i0 < n; i0 += e->n_batch) {
        const int m = std::min(e->n_batch, n - i0);
        const bool chunk_last = i0 + m == n;

        e->pos.assign((size_t) m * (tokens_in ? 1 : e->n_pos), 0);
        for (int i = 0; i < m; ++i) {
            for (int j = 0; j < (tokens_in ? 1 : std::min(e->n_pos, 3)); ++j) {
                e->pos[(size_t) j * m + i] = p0 + i0 + i;  // section-major layout
            }
        }
        e->n_seq_id.assign(m, 1);
        e->sid.assign(m, s);
        e->sidp.resize(m);
        for (int i = 0; i < m; ++i) e->sidp[i] = &e->sid[i];
        e->want.assign(m, o == 'a' || o == 'h');
        if ((o == 'l' || o == 'k') && chunk_last) e->want[m - 1] = 1;

        llama_batch b = {};
        b.n_tokens = m;
        b.token    = tokens_in ? const_cast<int32_t *>(tok) + i0 : nullptr;
        b.embd     = tokens_in ? nullptr : const_cast<float *>(emb) + (size_t) i0 * f.n_embd;
        b.pos      = e->pos.data();
        b.n_seq_id = e->n_seq_id.data();
        b.seq_id   = e->sidp.data();
        b.logits   = e->want.data();

        if (llama_decode(e->ctx, b) != 0) return "llama_decode failed (context full?)";
        for (int i = 0; i < m; ++i) {
            if (o == 'h') {
                const float * v = llama_get_embeddings_ith(e->ctx, i);
                e->out.insert(e->out.end(), v, v + f.n_embd);
            } else if (e->want[i]) {
                const float * l = llama_get_logits_ith(e->ctx, i);
                if (o == 'k') top_k(l, f.n_vocab, e->out);
                else          e->out.insert(e->out.end(), l, l + f.n_vocab);
            }
        }
    }
    *result = e->out.data();
    *n_result = e->out.size();
    return nullptr;
}

int blin_tokenize(const blin_engine * e, const char * text, int32_t * out, int cap) {
    return llama_tokenize(llama_model_get_vocab(e->model), text, (int32_t) strlen(text), out, cap, false, true);
}

int blin_piece(const blin_engine * e, int32_t token, char * out, int cap) {
    return llama_token_to_piece(llama_model_get_vocab(e->model), token, out, cap, 0, false);
}

int blin_is_end(const blin_engine * e, int32_t token) {
    return llama_vocab_is_eog(llama_model_get_vocab(e->model), token);
}
