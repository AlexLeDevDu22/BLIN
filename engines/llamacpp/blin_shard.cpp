// blin-shard: the BLIN engine (blin_engine.h) as a program, driven over stdin/stdout by blin/engines.py. One request at a time:
//   "I\n"          -> "OK 9\n" + n_embd n_vocab n_layer l0 l1 first last max_draft drafts   (as float32)
//   "P\n"          -> "OK n\n" + n bytes of JSON: what the shard takes and gives per token, {"in": [[name, width, ids], ...],
//                     "out": [...]}
//   "C\n"          -> "OK n\n" + n bytes of JSON: for the token table, for each layer of the model, then for its output head with
//                     the draft head, [bytes of weights, bytes of caches, bytes of weights read per token, [what crosses the
//                     cut before it, [] if it cannot be cut there]]
//   "V\n"          -> "OK n\n" + n bytes: the vocabulary. int32: the token that starts a text, -1 if none; for each token, the
//                     length of its text x 2, + 1 if it ends an answer; then the texts
//   "E n\n" + n bytes of text -> "OK m\n" + m int32 token ids
//   "B jobs\n"     a pass of several sequences: for each job a line
//        "seq pos n in out check draft min_p step temperature seed\n"
//        in: t = n int32 token ids (first shard), h = n*w_in 4-byte numbers from the shards before, b = both, the ids last
//        out, check, draft...: blin_engine.h
//        then their inputs, in the same order
//                  -> "OK n1 n2 ...\n" + for each job n float32, or if n < 0 an error message of -n bytes
//                     if it has marks, the sizes of what crossed them follow on the same line, and their floats after the results
//   "M s n l1 ...\n" -> tells what crosses the cuts before these n layers from now on, or s sums of it (blin_marks); "OK n\n" + n bytes of JSON:
//                     for each one, the parts made here. "ERR" if the model cannot be cut there
//   "T seq p\n"    -> drop positions >= p, p < 0: forget the sequence; 1 if the memory could do it
//   "L l0 l1\n"    -> compute only these layers from now on, among the ones loaded; 1 if they all are
// Errors of a whole request answer "ERR message\n".
// "blin-shard cards" only says which graphics cards this machine has.
#include "blin_engine.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static void reply(const float * v, size_t n) {
    printf("OK %zu\n", n);
    fwrite(v, sizeof(float), n, stdout);
    fflush(stdout);
}

static void reply(const std::string & text) {
    printf("OK %zu\n", text.size());
    fwrite(text.data(), 1, text.size(), stdout);
    fflush(stdout);
}

static std::string json(const std::vector<blin_part> & parts, int n) {
    std::string s;
    for (int i = 0; i < n; ++i) {
        s += (i ? ",[\"" : "[\"") + std::string(parts[i].name) + "\"," + std::to_string(parts[i].width) + "," + std::to_string(parts[i].ids) + "]";
    }
    return "[" + s + "]";
}

static void fail(const char * msg) {
    printf("ERR %s\n", msg);
    fflush(stdout);
}

int main(int argc, char ** argv) {
    if (argc == 2 && !strcmp(argv[1], "cards")) {  // [name, kind, free bytes, shared] of each graphics card, a line of JSON each
        std::vector<blin_card> all(64);
        const int n = blin_cards(all.data(), (int) all.size());
        for (int i = 0; i < std::min(n, (int) all.size()); ++i) {
            printf("[\"%s\", \"%s\", %lld, %d]\n", all[i].name, all[i].kind, (long long) all[i].memory, all[i].shared);
        }
        return 0;
    }
    if (argc < 4) {
        fprintf(stderr, "usage: %s model.gguf l0 l1 [n_ctx=4096] [n_gpu_layers=99] [threads=0] [n_seq=1] [draft_vocab=-1]\n", argv[0]);
        return 1;
    }
    const int n_ctx = argc > 4 ? atoi(argv[4]) : 4096;
    blin_engine * e = blin_open(argv[1], atoi(argv[2]), atoi(argv[3]), n_ctx, argc > 5 ? atoi(argv[5]) : 99,
                                argc > 6 ? atoi(argv[6]) : 0, argc > 7 ? atoi(argv[7]) : 1, 1, argc > 8 ? atoi(argv[8]) : -1);
    if (!e) return 1;
    blin_info f = blin_get_info(e);

    int marks = 0;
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
            marks = 0;
            reply(&ok, 1);
            continue;
        }
        if (op == 'M') {
            std::string rest = line;
            while (rest.back() != '\n' && fgets(line, sizeof line, stdin)) rest += line;
            char * at = &rest[1];
            const int sums = (int) strtol(at, &at, 10);
            std::vector<int> layers(std::min(std::max((int) strtol(at, &at, 10), 0), f.n_layer));
            for (int & l : layers) l = (int) strtol(at, &at, 10);
            marks = (int) layers.size();
            if (!blin_marks(e, layers.data(), marks, std::max(sums, 0))) {
                marks = 0;
                fail("the model cannot be cut there");
                continue;
            }
            std::vector<blin_part> parts(256);
            std::string s;
            for (int i = 0; i < marks; ++i) s += (i ? "," : "") + json(parts, blin_mark(e, i, parts.data(), (int) parts.size()));
            reply("[" + s + "]");
            continue;
        }
        if (op == 'P') {
            std::vector<blin_part> parts(256);
            const std::string in = json(parts, blin_parts(e, 0, parts.data(), (int) parts.size()));
            const std::string out = json(parts, blin_parts(e, 1, parts.data(), (int) parts.size()));
            reply("{\"in\":" + in + ",\"out\":" + out + "}");
            continue;
        }
        if (op == 'C') {
            std::vector<blin_part> parts(256);
            std::string s;
            for (int il = -1; il <= f.n_layer; ++il) {
                blin_cost c;
                const int n = blin_layer(e, il, &c, parts.data(), (int) parts.size());
                s += (s.empty() ? "[" : ",[") + std::to_string(c.weights) + "," + std::to_string(c.memory) + "," + std::to_string(c.reads) + "," + json(parts, n) + "]";
            }
            reply("[" + s + "]");
            continue;
        }
        if (op == 'V') {
            std::vector<int32_t> about = {blin_start(e)};
            std::string text, piece(64, 0);
            for (int t = 0; t < f.n_vocab; ++t) {
                int n = blin_piece(e, t, &piece[0], (int) piece.size());
                if (n < 0) {
                    piece.resize(-n);
                    n = blin_piece(e, t, &piece[0], (int) piece.size());
                }
                about.push_back(2*n + (blin_is_end(e, t) ? 1 : 0));
                text.append(piece, 0, n);
            }
            reply(std::string((const char *) about.data(), about.size()*sizeof(int32_t)) + text);
            continue;
        }
        if (op == 'E') {
            std::string text((size_t) std::max(atoi(line + 1), 0), 0);
            if (fread(&text[0], 1, text.size(), stdin) != text.size()) break;
            std::vector<int32_t> ids(text.size() + 16);
            const int n = blin_tokenize(e, text.data(), (int) text.size(), ids.data(), (int) ids.size());
            if (n < 0) {
                fail("this text cannot be cut into tokens");
                continue;
            }
            printf("OK %d\n", n);
            fwrite(ids.data(), sizeof(int32_t), n, stdout);
            fflush(stdout);
            continue;
        }
        const int n_jobs = op == 'B' ? atoi(line + 1) : 0;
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
                emb[j].resize((size_t) b.n * f.w_in);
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
        printf("OK");
        for (const blin_job & b : jobs) printf(" %lld", b.error ? -(long long) strlen(b.error) : (long long) b.n_y);
        for (const blin_job & b : jobs) if (marks) printf(" %zu", b.n_marks);
        printf("\n");
        for (const blin_job & b : jobs) {
            if (b.error) fwrite(b.error, 1, strlen(b.error), stdout);
            else         fwrite(b.y, sizeof(float), b.n_y, stdout);
        }
        for (const blin_job & b : jobs) if (marks) fwrite(b.marks, sizeof(float), b.n_marks, stdout);
        fflush(stdout);
    }
    blin_close(e);
    return 0;
}
