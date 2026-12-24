#pragma once
// BLIN engine: runs the layers [l0, l1) of a GGUF with the BLIN-patched llama.cpp, any model that llama.cpp runs and that
// writes word after word. What goes from one shard to the next is found in the graph of the model itself (llama-blin.h).
// The blin-shard program (miners on computers) and the iOS app are two thin shells around it.
// Not re-entrant: one call at a time.
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define BLIN_TOP_K 20
#define BLIN_MAX_DRAFT 16  // drafts one pass can carry: each one the recurrent layers may have to take back costs memory

typedef struct blin_engine blin_engine;

typedef struct {
    int n_embd, n_vocab, n_layer, l0, l1, first, last;
    int max_draft;  // how many tokens a pass can take back
    int drafts;     // 1 if this shard has a draft head: it can propose the next tokens
    int w_in, w_out;  // the numbers per token it takes from the layers before it, and gives to the ones after it
} blin_info;

// Between two shards a token is a row of 4-byte numbers, made of these: one vector of n_embd floats for most models
typedef struct {
    char name[64];  // the same on every machine
    int  width;     // numbers per token
    int  ids;       // 1: int32, not floats
} blin_part;

typedef struct {
    int64_t weights;  // bytes
    int64_t memory;   // bytes of its caches, for the n_seq conversations sharing n_ctx tokens
    int64_t reads;    // bytes of the weights that one token goes through: of the experts, only the ones it uses. For the tables of the
                      // words: what stays on the disk of the first machine
} blin_cost;

// The work of one sequence in one pass: n tokens from position pos. A position below the end of what the sequence
// holds takes the rest back first (drafts that were refused); position 0 starts the sequence again.
typedef struct {
    int seq, pos, n;
    const int32_t * tok;  // the n token ids: the input of the first shard; the last one needs them for out = 's'
    const float   * emb;  // n * w_in numbers: the input of the other shards
    // h = the n * w_out numbers for the next shard (non-last shard); on the last shard: l = logits of the last token, a = of every
    // token, k = top-K of the last token (K ids, then K logits), s = speculation, below
    char out;

    // out = 's': the last `check` tokens are drafts. The shard chooses the token after each one, keeps the drafts that
    // match, then proposes up to `draft` more tokens with its draft head. Result: kept, proposed, the top-K after each of
    // the kept + 1 tokens, then (id, probability) of each proposal. check = -1: a piece of a prompt, nothing to choose.
    int check, draft;
    float min_p;        // stop proposing once the chance that all proposals are right falls below this
    float step;         // what one more round of drafts costs, in tokens (0: do not count it). The jobs of a pass draft
                        // together, one token each per round, and all of them wait for the longest in the next pass: they
                        // stop once the chances of those that go on add up to less than this plus the min_p of every job
    float temperature;  // 0: always the most likely token
    uint64_t seed;

    const float * y;  // the result, valid until the next call
    size_t n_y;
    const float * marks;  // what crossed the marks (blin_marks): a row per token, one mark after the other. With sums, then come the
                          // numbers themselves of the first 32 tokens of a text, then of one in 8 (LLAMA_BLIN_TOLD), a row for each
    size_t n_marks;
    const char * error;  // what went wrong for this sequence, or NULL
} blin_job;

// The graphics cards of this machine. shared: its memory is that of the machine. With BLIN_CARD=i in the environment, blin_open
// computes on card i alone; without, on all of them, one after the other.
typedef struct {
    const char * name;  // "NVIDIA GeForce RTX 5090"
    const char * kind;  // what computes on it: "CUDA", "ROCm", "Vulkan", "MTL"
    int64_t memory;     // bytes that nobody uses now
    int shared;
} blin_card;
int blin_cards(blin_card * out, int max);

// Loads only the layers [l0, l1) of the file (l1 < 0: up to the last). NULL if it fails, or if the model cannot be cut there.
// l1 = l0: loads nothing, to ask how the model can be cut (blin_layer, blin_layers and blin_parts).
// use_mmap = 0, on a GPU only, reads them into memory: the file may then have holes where the other layers would be.
// draft_vocab, for the last shard: -1 = no draft head, 0 = drafts among the whole vocabulary, n = among the first n tokens.
blin_engine * blin_open(const char * gguf, int l0, int l1, int n_ctx, int n_gpu_layers, int threads, int n_seq, int use_mmap,
                        int draft_vocab);
void          blin_close(blin_engine * e);
blin_info     blin_get_info(const blin_engine * e);

// Computes only the layers [l0, l1) from now on, among the ones it loaded: the validator checks any part of the model with one
// copy of it. Every sequence starts again. Returns 0 if it did not load them all, or if the model cannot be cut there.
int blin_layers(blin_engine * e, int l0, int l1);

// What this shard takes (gives = 0) or gives (gives = 1), in the order of its rows. What came in and goes on unchanged is not
// given again: whoever hands the rows from one shard to the next keeps them by name. Returns how many parts there are.
int blin_parts(const blin_engine * e, int gives, blin_part * parts, int cap);

// Tells from now on, with the result of a job, what crossed the cuts before these layers, all inside the ones it computes: its work can
// then be checked one layer at a time. sums: the sums of so many groups of the numbers of each part, and the numbers of some tokens (0: all the numbers).
// The texts stay. blin_layers forgets the marks. Returns 0 if the model cannot be cut there.
int blin_marks(blin_engine * e, const int * layers, int n, int sums);

// What this shard makes of what crosses the i-th mark (the rest came in and goes on unchanged). Returns how many parts there are.
int blin_mark(const blin_engine * e, int i, blin_part * parts, int cap);

// Any layer of the model: what it costs, and all that crosses the cut before it (returns how many parts, 0 if the model cannot be
// cut there). layer = -1: the token table, n_layer: the output head and the draft head.
int blin_layer(blin_engine * e, int layer, blin_cost * cost, blin_part * before, int cap);

// Runs the jobs together, one per sequence. Each one gets its result or its error. On a model with a recurrent state, short jobs
// (up to BLIN_MAX_DRAFT + 1 tokens) all take the time of the longest one: llama.cpp only computes them together at equal length.
void blin_run(blin_engine * e, blin_job * jobs, int n_jobs);

// Drops positions >= p of a sequence (p < 0: forgets it). 1 if the memory could do it.
int blin_trim(blin_engine * e, int seq, int p);

// Text <-> tokens: the tokenizer of the model, from its file. Both return the length, or a negative
// number when `cap` is too small (its absolute value is the room needed).
int blin_tokenize(const blin_engine * e, const char * text, int len, int32_t * out, int cap);
int blin_piece(const blin_engine * e, int32_t token, char * out, int cap);
int blin_is_end(const blin_engine * e, int32_t token);
int blin_start(const blin_engine * e);  // the token that this model reads before any text, -1 if there is none

#ifdef __cplusplus
}
#endif
