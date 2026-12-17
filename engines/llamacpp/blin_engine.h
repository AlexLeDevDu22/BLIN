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

typedef struct blin_engine blin_engine;

typedef struct {
    int n_embd, n_vocab, n_layer, l0, l1, first, last;
} blin_info;

// Loads only the layers [l0, l1) of the file (l1 < 0: up to the last). NULL if it fails.
// use_mmap = 0 reads them into memory: the file may then have holes where the other layers would be.
blin_engine * blin_open(const char * gguf, int l0, int l1, int n_ctx, int n_gpu_layers, int threads, int n_seq, int use_mmap);
void          blin_close(blin_engine * e);
blin_info     blin_get_info(const blin_engine * e);

// Runs n tokens of sequence `seq` from position pos0. tok: token ids, for the first shard; emb: n * n_embd
// hidden states, for the others. out: h = hidden states of the n tokens (non-last shard), l = logits of the last
// token, a = logits of every token, k = top-K of the last token: K ids, K logits, then logsumexp (last shard).
// Returns NULL if it worked (the result stays valid until the next call), else what went wrong.
const char * blin_forward(blin_engine * e, int seq, int pos0, int n, const int32_t * tok, const float * emb, char out,
                          const float ** result, size_t * n_result);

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
