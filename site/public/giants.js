// What a line of big machines would do with the largest open models. A calculation, not a measure (docs/GIANTS.md): the
// website, the documents and the tests all use this file.
//
// For each pass, a machine reads the weights that its layers need, at a part of its memory speed, and computes; then the pass
// waits for the network once per machine. A pass carries one word and the four next ones, guessed by a small model: the giant
// checks them together, and keeps the good ones.

// The published files (Hugging Face, 22 December 2026). experts: GB of the experts, of which each token chooses a few per
// layer. rest: GB that every pass reads. active: parameters that one token uses.
export const MODELS = {
  kimi: {name: "Kimi K3.1 Pro", by: "Moonshot AI", params: 2780e9, active: 104e9, experts: 1446, rest: 115, chosen: [16, 896], layers: 93, width: 7168},
  deepseek: {name: "DeepSeek V4 Pro", by: "DeepSeek", params: 1599e9, active: 49e9, experts: 822, rest: 43, chosen: [6, 384], layers: 61, width: 7168},
  glm: {name: "GLM 5.3", by: "Z.ai", params: 753e9, active: 51e9, experts: 725, rest: 31, chosen: [8, 256], layers: 78, width: 6144},
};
export const size = (model) => model.experts + model.rest;  // GB
// gb: memory it has. lends: what we ask of it. gbs: memory speed, GB/s. tf: computing, TFLOPS in single precision (makers' figures)
export const MACHINES = {
  studio: {name: "512 GB workstation", like: "Mac Studio M5 Ultra", gb: 512, lends: 460, gbs: 1200, tf: 28},
  mini: {name: "128 GB AI mini PC", like: "DGX Spark", gb: 128, lends: 115, gbs: 273, tf: 30},
  gpu: {name: "96 GB GPU workstation", like: "RTX PRO 6000", gb: 96, lends: 88, gbs: 1792, tf: 125},
  gaming: {name: "32 GB gaming PC", like: "RTX 5090", gb: 32, lends: 29, gbs: 1792, tf: 105},
};
export const USED = 0.55;     // part of the memory speed, and of the computing, that engines reach
export const PASS = 5;        // tokens in a pass: the current one and four drafts
export const KEPT = 2.9;      // tokens kept per pass: the lowest of the eight published tests of a draft for Kimi K3.1 Pro
export const READING = 5.3;   // tokens per second: 238 words per minute, 0.75 word per token
// round trip to the relay by number of machines, ms: our simulation of the Earth (docs/ARCHITECTURE.md section 10)
const TRIP = [[100, 77], [1000, 39], [10000, 32], [100000, 27], [1000000, 26]];

export function wait(machines) {  // one step to the next machine, sent directly: half a round trip, and 2 ms to pack it
  const i = Math.max(1, TRIP.findIndex(([n]) => n >= machines)), [[a, x], [b, y]] = [TRIP[i - 1], TRIP[i]];
  const k = Math.min(1, Math.max(0, Math.log(machines / a) / Math.log(b / a)));
  return (x + (y - x) * k) / 2 + 2;
}
export function read(model, tokens) {  // GB read by a pass of so many tokens: they do not all choose the same experts
  const [some, all] = model.chosen;
  return model.rest + model.experts * (1 - (1 - some / all) ** tokens);
}
/** Milliseconds of one layer on a machine, for a pass of so many tokens. */
const work = (model, kind, tokens) => (read(model, tokens) / MACHINES[kind].gbs + tokens * 2 * model.active / 1e12 / MACHINES[kind].tf) / USED / model.layers * 1000;
/** Layers that a machine can hold: a layer is not cut in two. */
export const fits = (model, kind) => Math.floor(MACHINES[kind].lends / (size(model) / model.layers));
/** Shares the layers out: each one goes to the machine that would end first, among those with room. */
export function share(model, machines, tokens = PASS) {
  const got = machines.map(() => 0), room = machines.map((m) => fits(model, m)), ms = machines.map((m) => work(model, m, tokens));
  for (let left = model.layers; left; left--) {
    let best = -1;
    for (let i = 0; i < got.length; i++) if (got[i] < room[i] && (best < 0 || (got[i] + 1) * ms[i] < (got[best] + 1) * ms[best])) best = i;
    if (best < 0) return null;  // not enough room for the whole model
    got[best]++;
  }
  return got;
}
/** A line of machines (keys of MACHINES), with `together` answers in each pass and `ms` per step. null: too small. */
export function line(model, machines, ms = wait(1000), together = 1) {
  const tokens = together * PASS, layers = share(model, machines, tokens);
  if (!layers) return null;
  const stages = layers.map((n, i) => n * work(model, machines[i], tokens)).filter(Boolean);
  const pass = stages.reduce((a, b) => a + b, 0) + ms * stages.length;
  const people = Math.floor(together * pass / Math.max(...stages));  // the passes follow one another, as on an assembly line
  const all = people * KEPT / pass * 1000;
  return {layers, pass, each: KEPT / pass * 1000, people, all, mbps: all / KEPT * PASS * model.width * 1.0625 * 8 / 1e6};
}
export const SHARE = {studio: 0.3, gpu: 0.4, mini: 0.3};  // of the machines of a large network, an assumption
/** A network of so many machines, that all serve this model. */
export function network(model, machines, together = 1) {
  const out = {lines: 0, people: 0, all: 0, gb: 0};
  for (const [kind, part] of Object.entries(SHARE)) {
    const n = Math.ceil(model.layers / fits(model, kind)), lines = Math.floor(machines * part / n);
    const one = line(model, Array(n).fill(kind), wait(machines), together);
    out.lines += lines; out.people += lines * one.people; out.all += lines * one.all; out.gb += machines * part * MACHINES[kind].gb;
  }
  return {...out, each: out.people ? out.all / out.people : 0};
}
