// blin-shard: the BLIN engine (blin_engine.h) as a program, driven over stdin/stdout by blin/engines.py. One request at a time:
//   "I\n"          -> "OK 9\n" + n_embd n_vocab n_layer l0 l1 first last max_draft drafts   (as float32)
//   "B jobs\n"     a pass of several sequences: for each job a line
//        "seq pos n in out check draft min_p step temperature seed\n"
//        in: t = n int32 token ids (first shard), h = n*n_embd float32 hidden states, b = both, hidden states first
//        out, check, draft...: blin_engine.h
//        then their inputs, in the same order
//                  -> "OK n1 n2 ...\n" + for each job n float32, or if n < 0 an error message of -n bytes
//   "T seq p\n"    -> drop positions >= p, p < 0: forget the sequence; 1 if the memory could do it
//   "L l0 l1\n"    -> compute only these layers from now on, among the ones loaded; 1 if they all are
// Errors of a whole request answer "ERR message\n".
#include "blin_engine.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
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
        fprintf(stderr, "usage: %s model.gguf l0 l1 [n_ctx=4096] [n_gpu_layers=99] [threads=0] [n_seq=1] [draft_vocab=-1]\n", argv[0]);
        return 1;
    }
    const int n_ctx = argc > 4 ? atoi(argv[4]) : 4096;
    blin_engine * e = blin_open(argv[1], atoi(argv[2]), atoi(argv[3]), n_ctx, argc > 5 ? atoi(argv[5]) : 99,
                                argc > 6 ? atoi(argv[6]) : 0, argc > 7 ? atoi(argv[7]) : 1, 1, argc > 8 ? atoi(argv[8]) : -1);
    if (!e) return 1;
    blin_info f = blin_get_info(e);

    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        const char op = line[0];
        if (op == 'Q') {
            break;
        }
        if (op == 'I') {
            const float v[] = {(float) f.n_embd, (float) f.n_vocab, (float) f.n_layer, (float) f.l0, (float) f.l1,
                               (float) f.first, (float) f.last, (float) f.max_draft, (float) f.drafts};
            reply(v, 9);
            continue;
        }
        if (op == 'T') {
            int s = -1, p = -1;
            sscanf(line + 1, "%d %d", &s, &p);
            const float ok = (float) blin_trim(e, s, p);
            reply(&ok, 1);
            continue;
        }
        if (op == 'L') {
            int l0 = -1, l1 = -1;
            sscanf(line + 1, "%d %d", &l0, &l1);
            const float ok = (float) blin_layers(e, l0, l1);
            f = blin_get_info(e);
            reply(&ok, 1);
            continue;
        }
        // shortcut: the requests of the version before (one sequence, "F seq pos n in out" and "R seq"), for a validator
        // still running while its engine is rebuilt. To remove once every validator has restarted.
        if (op == 'R') {
            const float ok = (float) blin_trim(e, atoi(line + 1), -1);
            reply(&ok, 1);
            continue;
        }
        const bool old = op == 'F';
        const int n_jobs = old ? 1 : op == 'B' ? atoi(line + 1) : 0;
        if (n_jobs < 1 || n_jobs > 1024) {
            fail("unknown request");
            continue;
        }

        std::vector<blin_job> jobs(n_jobs);
        std::vector<std::vector<int32_t>> tok(n_jobs);
        std::vector<std::vector<float>> emb(n_jobs);
        std::vector<char> in(n_jobs);
        bool good = true;
        for (int j = 0; good && j < n_jobs; ++j) {
            blin_job & b = jobs[j];
            unsigned long long seed = 0;
            if (old) {
                good = sscanf(line + 1, "%d %d %d %c %c", &b.seq, &b.pos, &b.n, &in[j], &b.out) == 5 && b.n > 0 && b.n <= n_ctx;
                break;
            }
            good = fgets(line, sizeof line, stdin) &&
                   sscanf(line, "%d %d %d %c %c %d %d %f %f %f %llu", &b.seq, &b.pos, &b.n, &in[j], &b.out, &b.check, &b.draft,
                          &b.min_p, &b.step, &b.temperature, &seed) == 11 &&
                   b.n > 0 && b.n <= n_ctx && strchr("thb", in[j]);
            b.seed = seed;
        }
        if (!good) {  // the size of the inputs is unknown: the stream cannot go on
            fail("bad job");
            break;
        }
        for (int j = 0; good && j < n_jobs; ++j) {
            blin_job & b = jobs[j];
            b.tok = nullptr;
            b.emb = nullptr;
            if (in[j] != 't') {
                emb[j].resize((size_t) b.n * f.n_embd);
                good = fread(emb[j].data(), sizeof(float), emb[j].size(), stdin) == emb[j].size();
                b.emb = emb[j].data();
            }
            if (good && in[j] != 'h') {
                tok[j].resize(b.n);
                good = fread(tok[j].data(), sizeof(int32_t), b.n, stdin) == (size_t) b.n;
                b.tok = tok[j].data();
            }
        }
        if (!good) break;

        blin_run(e, jobs.data(), n_jobs);
        if (old && jobs[0].error) {
            fail(jobs[0].error);
            continue;
        }
        printf("OK");
        for (const blin_job & b : jobs) printf(" %lld", b.error ? -(long long) strlen(b.error) : (long long) b.n_y);
        printf("\n");
        for (const blin_job & b : jobs) {
            if (b.error) fwrite(b.error, 1, strlen(b.error), stdout);
            else         fwrite(b.y, sizeof(float), b.n_y, stdout);
        }
        fflush(stdout);
    }
    blin_close(e);
    return 0;
}
