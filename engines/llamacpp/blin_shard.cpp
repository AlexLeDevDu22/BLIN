// blin-shard: the BLIN engine (blin_engine.h) as a program, driven over stdin/stdout by blin/engines.py. One request at a time:
//   "I\n"                         -> "OK 7\n" + n_embd n_vocab n_layer l0 l1 first last   (as float32)
//   "F seq pos0 n in out\n" + x   -> "OK count\n" + count float32
//        in : t = n int32 token ids (first shard only), h = n*n_embd float32 hidden states
//        out: h = hidden states of the n tokens (non-last shard)
//             l = logits of the last token, a = logits of every token (last shard)
//             k = top-K of the last token: K ids, K logits, then logsumexp over the vocabulary
//   "R seq\n"                     -> forget the sequence
//   "T seq p\n"                   -> drop positions >= p; payload 1 if the memory could do it
// Errors answer "ERR message\n" and keep the stream in sync.
#include "blin_engine.h"

#include <cstdio>
#include <cstdlib>
#include <vector>

static void reply(const float * v, size_t n) {
    printf("OK %zu\n", n);
    fwrite(v, sizeof(float), n, stdout);
    fflush(stdout);
}

static void fail(const char * msg) {
    printf("ERR %s\n", msg);
    fflush(stdout);
}

int main(int argc, char ** argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s model.gguf l0 l1 [n_ctx=4096] [n_gpu_layers=99] [threads=0] [n_seq=1]\n", argv[0]);
        return 1;
    }
    const int n_ctx = argc > 4 ? atoi(argv[4]) : 4096;
    blin_engine * e = blin_open(argv[1], atoi(argv[2]), atoi(argv[3]), n_ctx, argc > 5 ? atoi(argv[5]) : 99,
                                argc > 6 ? atoi(argv[6]) : 0, argc > 7 ? atoi(argv[7]) : 1, 1);
    if (!e) return 1;
    const blin_info f = blin_get_info(e);

    char line[256];
    std::vector<int32_t> tok;
    std::vector<float> emb;
    while (fgets(line, sizeof line, stdin)) {
        const char op = line[0];
        if (op == 'Q') {
            break;
        }
        if (op == 'I') {
            const float v[] = {(float) f.n_embd, (float) f.n_vocab, (float) f.n_layer, (float) f.l0, (float) f.l1, (float) f.first, (float) f.last};
            reply(v, 7);
            continue;
        }
        if (op == 'R' || op == 'T') {
            int s = -1, p = -1;
            sscanf(line + 1, "%d %d", &s, &p);
            const float ok = (float) blin_trim(e, s, op == 'R' ? -1 : p);
            reply(&ok, 1);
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
        if (tokens_in) {
            tok.resize(n);
            if (fread(tok.data(), sizeof(int32_t), n, stdin) != (size_t) n) break;
        } else {
            const size_t n_in = (size_t) n * f.n_embd;
            emb.resize(n_in);
            if (fread(emb.data(), sizeof(float), n_in, stdin) != n_in) break;
        }
        const float * v;
        size_t n_v;
        const char * err = blin_forward(e, s, p0, n, tokens_in ? tok.data() : nullptr, tokens_in ? nullptr : emb.data(), o, &v, &n_v);
        if (err) fail(err);
        else     reply(v, n_v);
    }
    blin_close(e);
    return 0;
}
