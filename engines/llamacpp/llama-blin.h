#pragma once

// BLIN: runs the layers [l0, l1) of any model, on a machine that holds nothing else of it.
//
// The code of each architecture stays as it is: it builds the graph of the whole model. The weights and the caches of the
// layers that other machines hold are ghosts, tensors with a shape and no memory, and llama_blin_cut() keeps the part of the
// graph this machine computes. Where to cut is read in the graph itself: the fewest numbers per token through which all that
// the layers before a cut pass on to the layers after it goes. One vector for most models, four for DeepSeek V4, the banks
// of residuals for Kimi K3.

#include "ggml-backend.h"
#include "llama.h"

#include <map>
#include <string>
#include <vector>

struct llama_model;
struct llama_ubatch;
struct llm_graph_params;

// Tokens that a sequence may take back, refused drafts and fillers (BLIN_MAX_DRAFT): a cache that keeps a window of the last tokens
// keeps this many more, or the ones that come back into the window would be gone
constexpr int LLAMA_BLIN_BACK = 16;

// A buffer type that takes no memory, for what the other machines hold
ggml_backend_buffer_type_t llama_blin_ghost();

bool llama_blin_is_ghost(const ggml_tensor * t);

// The tables with one row per word of the vocabulary: the first machine reads the ones of the input, the last one holds the
// output head. The other weights that belong to no layer are small and every machine has them: some models use them everywhere.
bool llama_blin_is_table(const std::string & name);

// Which nodes of a graph this machine keeps. The whole graph is built again whenever the size of a batch changes, always at the
// same place and node for node the same: what was decided the first time holds, and a model of 93 layers costs little more to
// each of the machines that share it than a small one.
struct llama_blin_plan {
    std::vector<const void *> links;           // every node of the graph: where it is, what it computes, what it reads
    std::vector<int> keep, in, out, marks;     // in the order of the graph, those of each mark after those of the one before
    std::vector<std::pair<int, int>> views;    // nodes that are views of something that comes in: which node, of which part
    std::vector<char> results, fused;          // which results of the graph stay
};

// The rows this machine takes from the layers before it and gives to the layers after it, in the order of the batch
struct llama_blin_io {
    std::vector<llama_blin_part> in, out;
    std::vector<llama_blin_part> before, after;  // all that crosses the cuts on both sides, from here or not
    std::vector<int> marks;  // the cuts before these layers, inside: what crosses them is told as well
    std::vector<std::vector<llama_blin_part>> marked, crossed;  // for each of them: what is made here, and all of it
    int32_t w_in    = 0;  // numbers per token
    int32_t w_out   = 0;
    int32_t w_marks = 0;
    int32_t sums    = 0;  // of a mark, only the sums of so many groups of numbers, for each part (0: the numbers)
    int32_t wide(int32_t width) const { return sums && width % sums == 0 ? sums : width; }
    bool    learn  = false;  // this is the trial batch: it says what crosses
    bool    known  = false;

    std::vector<llama_blin_plan> plans;
    size_t used = 0;

    const float * x = nullptr;
    std::vector<float> y, z;  // what goes out, what crosses the marks
    std::map<int32_t, std::vector<float>> told;  // with sums, the numbers themselves of some tokens of the batch (LLAMA_BLIN_TOLD)
};

// What a layer costs and what crosses the cut before it (nothing where the model cannot be cut), from the graph of a whole model:
// first the token table, then each layer, then the output head with the draft head
struct llama_blin_costs {
    llama_blin_layer cost = {};
    std::vector<llama_blin_part> before;
};

std::vector<llama_blin_costs> llama_blin_weigh(ggml_cgraph * gf, const llama_model & model, int64_t n_tokens);

// Keeps the layers [cparams.blin_l0, cparams.blin_l1) of the graph just built. Throws if the model cannot be cut there.
void llama_blin_cut(const llm_graph_params & params);

// Throws if a graph reads something that is on another machine
void llama_blin_check(ggml_cgraph * gf);

// Copies what a micro-batch gives to the next layers into io.y, and what crosses the marks into io.z and io.told
void llama_blin_read(llama_blin_io & io, const std::vector<ggml_tensor *> & out, const llama_ubatch & ubatch);
