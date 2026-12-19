#pragma once
// BLIN engine: runs one layer range [l0, l1) of a Qwen3.5 GGUF with the BLIN-patched llama.cpp.
// The blin-shard program (miners on computers) and the iOS app are two thin shells around it.
// Not re-entrant: one call at a time, and one engine per process (the layer range goes through the environment).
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
} blin_info;

// The work of one sequence in one pass: n tokens from position pos. A position below the end of what the sequence
// holds takes the rest back first (drafts that were refused); position 0 starts the sequence again.
typedef struct {
    int seq, pos, n;
    const int32_t * tok;  // the n token ids: the input of the first shard; the last one needs them for out = 's'
    const float   * emb;  // n * n_embd hidden states: the input of the other shards
    // h = hidden states of the n tokens (non-last shard); on the last shard: l = logits of the last token, a = of every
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
    const char * error;  // what went wrong for this sequence, or NULL
} blin_job;

// Loads only the layers [l0, l1) of the file (l1 < 0: up to the last). NULL if it fails.
// use_mmap = 0, on a GPU only, reads them into memory: the file may then have holes where the other layers would be.
// draft_vocab, for the last shard: -1 = no draft head, 0 = drafts among the whole vocabulary, n = among the first n tokens.
blin_engine * blin_open(const char * gguf, int l0, int l1, int n_ctx, int n_gpu_layers, int threads, int n_seq, int use_mmap,
                        int draft_vocab);
void          blin_close(blin_engine * e);
blin_info     blin_get_info(const blin_engine * e);

// Computes only the layers [l0, l1) from now on, among the ones it loaded: the validator checks any part of the model with one
// copy of it. Every sequence starts again. Returns 0 if it did not load them all.
int blin_layers(blin_engine * e, int l0, int l1);

// Runs the jobs together, one per sequence. Each one gets its result or its error. Short jobs (up to BLIN_MAX_DRAFT + 1
// tokens) all take the time of the longest one: llama.cpp computes sequences together only if they are of equal length.
void blin_run(blin_engine * e, blin_job * jobs, int n_jobs);

// Drops positions >= p of a sequence (p < 0: forgets it). 1 if the memory could do it.
int blin_trim(blin_engine * e, int seq, int p);

// Text <-> tokens, for a device that runs the whole model by itself. Both return the length, or a negative
// number when `cap` is too small (its absolute value is the room needed).
int blin_tokenize(const blin_engine * e, const char * text, int32_t * out, int cap);
int blin_piece(const blin_engine * e, int32_t token, char * out, int cap);
int blin_is_end(const blin_engine * e, int32_t token);

#ifdef __cplusplus
}
#endif
