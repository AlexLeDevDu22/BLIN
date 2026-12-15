// blin-shard: run one layer range [l0, l1) of a Qwen3.5 GGUF with the BLIN-patched llama.cpp,
// driven over stdin/stdout by blin/engines.py. One request at a time:
//   "I\n"                         -> "OK 7\n" + n_embd n_vocab n_layer l0 l1 first last   (as float32)
//   "F seq pos0 n in out\n" + x   -> "OK count\n" + count float32
//        in : t = n int32 token ids (first shard only), h = n*n_embd float32 hidden states
//        out: h = hidden states of the n tokens (non-last shard)
//             l = logits of the last token, a = logits of every token (last shard)
//             k = top-K of the last token: K ids, K logits, then logsumexp over the vocabulary
//   "R seq\n"                     -> forget the sequence
//   "T seq p\n"                   -> drop positions >= p; payload 1 if the memory could do it
// Errors answer "ERR message\n" and keep the stream in sync.
#include "llama.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <thread>
#include <vector>

static const int TOP_K = 20;

static void reply(const std::vector<float> & v) {
    printf("OK %zu\n", v.size());
    fwrite(v.data(), sizeof(float), v.size(), stdout);
    fflush(stdout);
}

static void fail(const char * msg) {
    printf("ERR %s\n", msg);
    fflush(stdout);
}

static void top_k(const float * logits, int n_vocab, std::vector<float> & out) {
    std::vector<int> idx(n_vocab);
    std::iota(idx.begin(), idx.end(), 0);
    std::partial_sort(idx.begin(), idx.begin() + TOP_K, idx.end(), [&](int a, int b) { return logits[a] > logits[b]; });
    const float mx = logits[idx[0]];
    double sum = 0.0;
    for (int i = 0; i < n_vocab; ++i) {
        sum += std::exp((double) logits[i] - mx);
    }
    for (int i = 0; i < TOP_K; ++i) out.push_back((float) idx[i]);  // ids < 2^24 are exact in float32
    for (int i = 0; i < TOP_K; ++i) out.push_back(logits[idx[i]]);
    out.push_back(mx + (float) std::log(sum));
}

int main(int argc, char ** argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s model.gguf l0 l1 [n_ctx=4096] [n_gpu_layers=99] [threads=0] [n_seq=1]\n", argv[0]);
        return 1;
    }
    const int n_ctx   = argc > 4 ? atoi(argv[4]) : 4096;
    const int ngl     = argc > 5 ? atoi(argv[5]) : 99;
    int       threads = argc > 6 ? atoi(argv[6]) : 0;
    const int n_seq   = argc > 7 ? atoi(argv[7]) : 1;
    if (threads <= 0) {
        threads = (int) std::thread::hardware_concurrency();
    }

    // read by the patched Qwen3.5 loader: only these layers get loaded, cached and computed
    setenv("BLIN_LAYER_START", argv[2], 1);
    setenv("BLIN_LAYER_END", argv[3], 1);

    llama_backend_init();
    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = ngl;
    llama_model * model = llama_model_load_from_file(argv[1], mp);
    if (!model) {
        fprintf(stderr, "blin-shard: cannot load %s\n", argv[1]);
        return 1;
    }

    const int  n_layer = llama_model_n_layer(model);
    const int  n_embd  = llama_model_n_embd(model);
    const int  n_vocab = llama_vocab_n_tokens(llama_model_get_vocab(model));
    const int  l0      = atoi(argv[2]);
    const int  l1      = atoi(argv[3]) < 0 ? n_layer : std::min(atoi(argv[3]), n_layer);
    const bool first   = l0 <= 0;
    const bool last    = l1 >= n_layer;
    const llama_rope_type rope = llama_model_rope_type(model);
    // M-RoPE takes 4 position sections per vector input; a text token sits at [p, p, p, 0]
    const int n_pos = (rope == LLAMA_ROPE_TYPE_MROPE || rope == LLAMA_ROPE_TYPE_IMROPE) ? 4 : 1;

    llama_context_params cp = llama_context_default_params();
    cp.n_ctx           = n_ctx;
    cp.n_batch         = 512;
    // The last shard's compute buffer holds logits for a whole micro-batch: n_vocab x n_ubatch floats,
    // 485 MiB at 512 for a 248k vocabulary. Usually only the last token's logits are needed.
    cp.n_ubatch        = last ? 64 : 512;
    cp.n_seq_max       = n_seq;
    cp.n_threads       = threads;
    cp.n_threads_batch = threads;
    cp.embeddings      = !last;  // a non-last shard outputs the hidden state of every token
    cp.pooling_type    = LLAMA_POOLING_TYPE_NONE;
    llama_context * ctx = llama_init_from_model(model, cp);
    if (!ctx) {
        fprintf(stderr, "blin-shard: cannot create context\n");
        return 1;
    }
    llama_memory_t mem = llama_get_memory(ctx);
    fprintf(stderr, "blin-shard: layers [%d, %d) of %d, n_embd %d, first %d, last %d, threads %d\n",
            l0, l1, n_layer, n_embd, first, last, threads);

    char line[256];
    std::vector<int32_t> tok;
    std::vector<float> emb, out;
    std::vector<llama_pos> pos;
    std::vector<int32_t> n_seq_id;
    std::vector<llama_seq_id> sid;
    std::vector<llama_seq_id *> sidp;
    std::vector<int8_t> want;

    while (fgets(line, sizeof line, stdin)) {
        const char op = line[0];
        if (op == 'Q') {
            break;
        }
        if (op == 'I') {
            reply({(float) n_embd, (float) n_vocab, (float) n_layer, (float) l0, (float) l1, (float) first, (float) last});
            continue;
        }
        if (op == 'R' || op == 'T') {
            int s = 0, p = -1;
            if (sscanf(line + 1, "%d %d", &s, &p) < 1 || s < 0 || s >= n_seq) {
                fail("bad sequence");
                continue;
            }
            const bool ok = llama_memory_seq_rm(mem, s, op == 'R' ? -1 : p, -1);
            reply({ok ? 1.0f : 0.0f});
            continue;
        }
        if (op != 'F') {
            fail("unknown op");
            continue;
        }

        int s, p0, n;
        char in, o;
        if (sscanf(line + 1, "%d %d %d %c %c", &s, &p0, &n, &in, &o) != 5 || n <= 0 || n > n_ctx || (in != 't' && in != 'h')) {
            fail("bad header");  // payload size unknown: the client must not send one after a bad header
            continue;
        }
        const bool tokens_in = in == 't';
        const size_t n_in = tokens_in ? (size_t) n : (size_t) n * n_embd;
        if (tokens_in) {
            tok.resize(n);
            if (fread(tok.data(), sizeof(int32_t), n_in, stdin) != n_in) break;
        } else {
            emb.resize(n_in);
            if (fread(emb.data(), sizeof(float), n_in, stdin) != n_in) break;
        }
        if (s < 0 || s >= n_seq)              { fail("bad sequence"); continue; }
        if (tokens_in != first)               { fail("the first shard takes token ids, the others hidden states"); continue; }
        if ((o == 'h') == last || !strchr("hlak", o)) { fail("the last shard returns logits (l, a, k), the others hidden states (h)"); continue; }

        out.clear();
        bool ok = true;
        for (int i0 = 0; i0 < n && ok; i0 += (int) cp.n_batch) {
            const int m = std::min((int) cp.n_batch, n - i0);
            const bool chunk_last = i0 + m == n;

            pos.assign((size_t) m * (tokens_in ? 1 : n_pos), 0);
            for (int i = 0; i < m; ++i) {
                for (int j = 0; j < (tokens_in ? 1 : std::min(n_pos, 3)); ++j) {
                    pos[(size_t) j * m + i] = p0 + i0 + i;  // section-major layout
                }
            }
            n_seq_id.assign(m, 1);
            sid.assign(m, s);
            sidp.resize(m);
            for (int i = 0; i < m; ++i) sidp[i] = &sid[i];
            want.assign(m, o == 'a' || o == 'h');
            if ((o == 'l' || o == 'k') && chunk_last) want[m - 1] = 1;

            llama_batch b = {};
            b.n_tokens = m;
            b.token    = tokens_in ? tok.data() + i0 : nullptr;
            b.embd     = tokens_in ? nullptr : emb.data() + (size_t) i0 * n_embd;
            b.pos      = pos.data();
            b.n_seq_id = n_seq_id.data();
            b.seq_id   = sidp.data();
            b.logits   = want.data();

            if (llama_decode(ctx, b) != 0) {
                ok = false;
                break;
            }
            for (int i = 0; i < m; ++i) {
                if (o == 'h') {
                    const float * e = llama_get_embeddings_ith(ctx, i);
                    out.insert(out.end(), e, e + n_embd);
                } else if (want[i]) {
                    const float * l = llama_get_logits_ith(ctx, i);
                    if (o == 'k') top_k(l, n_vocab, out);
                    else          out.insert(out.end(), l, l + n_vocab);
                }
            }
        }
        if (ok) reply(out);
        else    fail("llama_decode failed (context full?)");
    }

    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
    return 0;
}
