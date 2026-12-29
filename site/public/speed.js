// How fast a line of machines would answer, by calculation: no AI runs here. The page /simulation shows it, docs/SIMULATION.md says how
// it is counted, tests/test_site.py compares it with the layers that we timed and with what others have measured.
import {MACHINES, MODELS} from "./giants.js";

// gb: GB that the first layers of a line and all the others weigh. chosen: experts that a word wakes in a layer, out of how many. experts: GB of them.
// rest: GB that every pass reads. pieces: layers between two places where the model can be cut. wide: numbers that a word sends to the next machine.
// state: GB that a person's 1,024 words take, on the whole line. drafts: it has a layer that guesses the next words
const ones = (n) => Array(n).fill(1), fours = (n) => Array(n).fill(4);
export const AIS = {
  kimi: {...MODELS.kimi, bits: 4, pieces: ones(93), wide: 35840, state: 0.904, drafts: false},
  deepseek: {...MODELS.deepseek, bits: 4, pieces: [3, ...ones(58)], wide: 28672, state: 0.163, drafts: true},
  glm: {...MODELS.glm, bits: 8, pieces: [1, 1, ...fours(19)], wide: 6144, state: 0.101, drafts: true},
  flash: {name: "DeepSeek V4.1 Flash", by: "DeepSeek", params: 748e9, active: 16e9, experts: 290.4, rest: 7.4, chosen: [6, 384], layers: 40, bits: 8, pieces: [1, 1, 6, 6, 6, ...fours(5)], wide: 21124, state: 0.065, drafts: false},
  qwen: {name: "Qwen3.5 397B", by: "Alibaba", params: 397e9, active: 17e9, experts: 235, rest: 8.6, chosen: [10, 512], layers: 60, bits: 4, pieces: ones(60), wide: 4096, state: 0.297, drafts: true},
  oss: {name: "gpt-oss 120B", by: "OpenAI", params: 117e9, active: 5.1e9, experts: 61, rest: 3.2, chosen: [4, 128], layers: 36, bits: 4, pieces: ones(36), wide: 2880, state: 0.076, drafts: false},
};
// lends: GB that it lends, nine tenths of what it has. gbs: memory speed, GB/s. tf: computing, TFLOPS in single precision (makers' figures)
export const KINDS = {
  b200: {name: "NVIDIA B200", gb: 180, lends: 162, gbs: 7700, tf: 75},
  h200: {name: "NVIDIA H200", gb: 141, lends: 127, gbs: 4800, tf: 67},
  gpu: {...MACHINES.gpu, name: "RTX PRO 6000"},
  gaming: {...MACHINES.gaming, name: "RTX 5090"},
  studio: {...MACHINES.studio, name: "Mac Studio M5 Ultra"},
  mini: {...MACHINES.mini, name: "DGX Spark"},
};
/** From a machine to the next, in ms: both reach the network, then the cable (scripts/scale.py). */
export const hop = (km) => (2 * 3.5 + Math.min(km, 1000) * 0.032 + Math.max(km - 1000, 0) * 0.014) / 2;
export const PLACES = {room: {name: "room", ms: 0.2, gbit: 10}, city: {name: "city", ms: hop(30), gbit: 1}, country: {name: "country", ms: hop(400), gbit: 1},
  continent: {name: "continent", ms: hop(1500), gbit: 1}, world: {name: "world", ms: hop(8000), gbit: 1}};

const READS = 0.7;  // what an engine gets of the memory speed that makers give. An assumption
const computes = (words) => Math.min(0.8, 0.3 * Math.max(1, words / 100) ** 0.6);  // and of their TFLOPS: the more words together, the better. It fits the layers that we timed
export const KEPT = 0.7;  // of what it promises, over a day: people read before they ask again, and the network checks. Six regions on a virtual clock (docs/MEASURES.md, 14)
const FIXED = 0.8;  // ms that a machine spends on each pass, whatever it computes
const WAIT = 0.25;  // a pass waits for a quarter of the one under way, on a machine that never stops
const DRAFT = [3, 2.1];  // words that a guess sends, words that are kept
const QUESTION = 512;  // words that a question is read by

/** GB read for so many words computed together: they share the rest of the model, and the experts that several of them wake. */
export const reads = (ai, words) => ai.rest + ai.experts * (1 - (1 - ai.chosen[0] / ai.chosen[1]) ** words);
/** ms that the whole model would take on this machine, for so many words computed together. */
export const takes = (ai, m, words) => reads(ai, words) / (m.gbs * READS) * 1000 + 2 * ai.active * words / (m.tf * 1e12 * computes(words)) * 1000;

const pieceBefore = (ai, layer) => { let at = 0; for (const p of ai.pieces) if ((at += p) === layer) return p; };
const gb = (ai) => (ai.experts + ai.rest) / ai.layers;
/** GB of the largest piece that cannot be cut: a machine that lends less may have no place in a line. */
export const piece = (ai) => Math.max(...ai.pieces) * gb(ai);
/** The layers of each machine, so that the slowest is as fast as possible. null: they do not hold the model. */
export function cut(ai, crew, people = 8) {
  const each = gb(ai) + ai.state * people / ai.layers, ms = crew.map((m) => takes(ai, m, 8) / ai.layers);
  const deal = (most) => {
    const got = []; let p = 0;
    crew.forEach((m, i) => { let n = 0; for (const left = crew.length - i - 1; p < ai.pieces.length - left && (n + ai.pieces[p]) * each <= m.lends && (n + ai.pieces[p]) * ms[i] <= most; p++) n += ai.pieces[p]; got.push(n); });
    return p === ai.pieces.length && got.every(Boolean) ? got : null;
  };
  let lo = 0, hi = Math.max(...ms) * ai.layers, best = deal(hi);
  if (!best) return null;
  for (let i = 0; i < 24; i++) { const mid = (lo + hi) / 2, found = deal(mid); if (found) { best = found; hi = mid; } else lo = mid; }
  for (let moved = true; moved;) {  // the last ones have what is left: a machine hands a piece over to the next one, as long as it is still the slower of the two
    moved = false;
    for (let i = 0, end = 0; i < crew.length - 1; i++) {
      end += best[i]; const piece = pieceBefore(ai, end);
      if (best[i] > piece && (best[i + 1] + piece) * each <= crew[i + 1].lends && (best[i + 1] + piece) * ms[i + 1] < best[i] * ms[i] - 1e-9) { best[i] -= piece; best[i + 1] += piece; end -= piece; moved = true; }
    }
  }
  return best;
}
/** People whose words fit in the memory that is left. */
export const seats = (ai, crew, layers) => Math.floor(Math.min(...crew.map((m, i) => (m.lends - layers[i] * gb(ai)) / (ai.state * layers[i] / ai.layers))) + 1e-9);

function work(ai, crew, layers, place, people, [sent, kept]) {
  const share = layers.map((n) => n / ai.layers), link = (words) => crew.length > 1 ? words * ai.wide * 1.0625 * 8 / (place.gbit * 1e6) : 0;
  const question = crew.map((m) => takes(ai, m, QUESTION) / QUESTION);  // for each word that it writes, a line reads one of a question
  const at = (b) => {
    const stages = crew.map((m, i) => share[i] * (takes(ai, m, b * sent) + b * kept * question[i]) + FIXED), slowest = Math.max(...stages, link(b * sent));
    return {stages, slowest, alone: stages.reduce((s, x) => s + x, 0) + (crew.length + 1) * place.ms + (crew.length - 1) * link(b * sent)};
  };
  const holds = (b) => { const a = at(b); return b * (a.alone + WAIT * a.stages.reduce((s, x) => s + x, 0)) / a.slowest; };  // people that batches of b keep busy
  let b = 1, busy = Math.min(1, people / holds(1));
  if (busy === 1) { let hi = 2; while (holds(hi) < people) hi *= 2; for (let lo = 1, i = 0; i < 40; i++) { b = (lo + hi) / 2; if (holds(b) < people) lo = b; else hi = b; } }
  const a = at(b), pass = busy < 1 ? a.alone + WAIT * busy * a.stages.reduce((s, x) => s + x, 0) : people * a.slowest / b;
  return {each: 1000 * kept / pass, all: 1000 * kept * people / pass, pass, stages: a.stages, together: b, slowest: a.slowest, drafts: sent > 1};
}
/** What a line gives to so many people at once. A word leaves the validator, crosses every machine and comes back to it. null: it does not hold the model. */
export function line(ai, crew, place, people) {
  const layers = crew.length && crew.length <= ai.pieces.length ? cut(ai, crew) ?? cut(ai, crew, 1) : null;
  if (!layers) return null;
  const room = seats(ai, crew, layers), served = Math.max(1, Math.min(people, room));
  const ways = [[1, 1], ...(ai.drafts ? [DRAFT] : [])].map((d) => work(ai, crew, layers, place, served, d)), best = ways.reduce((x, y) => y.all > x.all ? y : x);
  const first = crew.reduce((s, m, i) => s + layers[i] / ai.layers * takes(ai, m, QUESTION), 0) + (crew.length + 1) * place.ms + (crew.length - 1) * QUESTION * ai.wide * 1.0625 * 8 / (place.gbit * 1e6);
  return {...best, layers, room, served, first};
}
