// The largest open models, the machines that share them, and what a network of these machines gives (docs/GIANTS.md): the
// website, the documents and the tests all use this file.

// Read in the header of the published files, as our engine loads them (scripts/giants.py, 23 December 2026). experts: GB of the
// experts, of which each token chooses a few per layer. rest: GB that every pass reads. active: parameters that one token uses.
// together: layers that cannot be cut from one another
export const MODELS = {
  kimi: {name: "Kimi K3.1 Pro", by: "Moonshot AI", params: 2780e9, active: 104e9, experts: 1451, rest: 109, chosen: [16, 896], layers: 93, width: 7168},
  deepseek: {name: "DeepSeek V4 Pro", by: "DeepSeek", params: 1599e9, active: 49e9, experts: 840, rest: 25, chosen: [6, 384], layers: 61, width: 7168},
  glm: {name: "GLM 5.3", by: "Z.ai", params: 753e9, active: 40e9, experts: 786, rest: 17, chosen: [8, 256], layers: 78, width: 6144, together: 4},
};
export const size = (model) => model.experts + model.rest;  // GB
// gb: memory it has. lends: what we ask of it. gbs: memory speed, GB/s. tf: computing, TFLOPS in single precision (makers' figures)
export const MACHINES = {
  studio: {name: "512 GB workstation", like: "Mac Studio M5 Ultra", gb: 512, lends: 460, gbs: 1200, tf: 28},
  mini: {name: "128 GB AI mini PC", like: "DGX Spark", gb: 128, lends: 115, gbs: 273, tf: 30},
  gpu: {name: "96 GB GPU workstation", like: "RTX PRO 6000", gb: 96, lends: 88, gbs: 1792, tf: 125},
  gaming: {name: "32 GB gaming PC", like: "RTX 5090", gb: 32, lends: 29, gbs: 1792, tf: 105},
};
export const read = (model) => model.rest + model.experts * model.chosen[0] / model.chosen[1];  // GB read for one token
/** What a layer costs a machine, next to the others. */
const work = (model, kind) => read(model) / MACHINES[kind].gbs + 2 * model.active / 1e12 / MACHINES[kind].tf;
/** Layers that a machine can hold: a layer is not cut in two. */
export const fits = (model, kind, n = model.together ?? 1) => Math.floor(MACHINES[kind].lends / (size(model) / model.layers * n)) * n;
/** Shares the layers out: each one goes to the machine that would end first, among those with room. */
export function share(model, machines) {
  const got = machines.map(() => 0), room = machines.map((m) => fits(model, m)), ms = machines.map((m) => work(model, m));
  for (let left = model.layers, n; left; left -= n) {
    let best = -1; n = Math.min(left, model.together ?? 1);
    for (let i = 0; i < got.length; i++) if (got[i] < room[i] && (best < 0 || (got[i] + 1) * ms[i] < (got[best] + 1) * ms[best])) best = i;
    if (best < 0) return null;  // not enough room for the whole model
    got[best] += n;
  }
  return got;
}
// What the network's own planner makes of so many machines spread over the Earth: machines, copies of the model awake, answers at
// once, tokens per second. Three in ten are 512 GB workstations, four have a 96 GB card, three are mini PCs (an assumption).
// Written by scripts/scale.py world, in docs/perf/world.json
const NETWORK = {
  kimi: [[100, 10, 429, 252], [1000, 105, 2593, 1915], [10000, 1025, 22509, 19364], [100000, 10414, 227792, 206707]],
  deepseek: [[100, 20, 794, 877], [1000, 203, 5818, 8959], [10000, 2037, 46327, 89605], [100000, 20190, 403174, 887796]],
  glm: [[100, 21, 811, 891], [1000, 213, 5698, 8353], [10000, 2118, 40787, 82139], [100000, 21184, 320323, 804035]],
};
export const HOP = 15.6;  // ms from a machine to the next one of its line, in the network of 10,000 machines
/** A network of so many machines, that all serve this model: between two planned networks, each figure follows a power law. */
export function network(model, machines) {
  const plans = NETWORK[Object.keys(MODELS).find((k) => MODELS[k] === model)];
  const i = Math.min(plans.length - 1, Math.max(1, plans.findIndex(([n]) => n >= machines))), a = plans[i - 1], b = plans[i];
  const k = Math.log(machines / a[0]) / Math.log(b[0] / a[0]), [lines, people, all] = [1, 2, 3].map((j) => a[j] * (b[j] / a[j]) ** k);
  return {lines: Math.round(lines), people, all, each: all / people};
}
