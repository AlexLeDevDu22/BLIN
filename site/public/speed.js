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
  mistral: {name: "Mistral 5 Flash", by: "Mistral AI", params: 422e9, active: 24.1e9, experts: 218.9, rest: 14.2, chosen: [10, 512], layers: 52, bits: 4, pieces: ones(52), wide: 16896, state: 0.135, drafts: false, fresh: "released on 17 December 2026"},  // its layer that guesses comes in a file of its own: not used yet
  qwen: {name: "Qwen3.5 397B", by: "Alibaba", params: 397e9, active: 17e9, experts: 235, rest: 8.6, chosen: [10, 512], layers: 60, bits: 4, pieces: ones(60), wide: 4096, state: 0.297, drafts: true},
  small: {name: "DeepSeek V4 Flash", by: "DeepSeek", params: 291e9, active: 13e9, experts: 148.4, rest: 6.7, chosen: [6, 256], layers: 43, bits: 4, pieces: [3, ...ones(40)], wide: 16384, state: 0.113, drafts: true},
  q122: {name: "Qwen3.5 122B", by: "Alibaba", params: 122e9, active: 10e9, experts: 124.9, rest: 5, chosen: [8, 256], layers: 48, bits: 8, pieces: ones(48), wide: 3072, state: 0.238, drafts: true},
  oss: {name: "gpt-oss 120B", by: "OpenAI", params: 117e9, active: 5.1e9, experts: 61, rest: 3.2, chosen: [4, 128], layers: 36, bits: 4, pieces: ones(36), wide: 2880, state: 0.076, drafts: false},
  q35: {name: "Qwen3.5 35B", by: "Alibaba", params: 35e9, active: 3e9, experts: 35.45, rest: 1.55, chosen: [8, 256], layers: 40, bits: 8, pieces: ones(40), wide: 2048, state: 0.117, drafts: true},
  q9: {name: "Qwen3.5 9B", by: "Alibaba", params: 9e9, active: 9e9, experts: 2.24, rest: 7.36, chosen: [0, 1], layers: 32, bits: 8, pieces: ones(32), wide: 4096, state: 0.111, drafts: true},  // no expert: 2.24 GB is its table of words, that a pass does not read
};
// lends: GB that it lends, nine tenths of what it has. gbs: memory speed, GB/s. tf: computing, TFLOPS in single precision (makers' figures)
export const KINDS = {  // the smallest first: the router begins with them
  r5060: {name: "RTX 5060", gb: 8, lends: 7.2, gbs: 448, tf: 19},
  r3060: {name: "RTX 3060", gb: 12, lends: 10.8, gbs: 360, tf: 12.7},
  r5080: {name: "RTX 5080", gb: 16, lends: 14.4, gbs: 960, tf: 56},
  r4090: {name: "RTX 4090", gb: 24, lends: 21.6, gbs: 1008, tf: 82},
  gaming: {...MACHINES.gaming, name: "RTX 5090"},
  gpu: {...MACHINES.gpu, name: "RTX PRO 6000"},
  mini: {...MACHINES.mini, name: "DGX Spark"},
  h200: {name: "NVIDIA H200", gb: 141, lends: 127, gbs: 4800, tf: 67},
  b200: {name: "NVIDIA B200", gb: 180, lends: 162, gbs: 7700, tf: 75},
  studio: {...MACHINES.studio, name: "Mac Studio"},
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
  const rate = people / b / pass;  // passes that end each ms: a machine works for each of them, and waits for its turn the rest of the time
  return {each: 1000 * kept / pass, all: 1000 * kept * people / pass, pass, works: a.stages.map((ms) => Math.min(1, ms * rate)), stages: a.stages, together: b, slowest: a.slowest, drafts: sent > 1};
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

const CALM = 0.8;  // of the speed of someone alone, that everyone keeps on a line: it takes no more people than that
const GOOD = 20;  // tokens per second for someone alone, four times what people read: the router asks for no larger machine beyond
const MOST = 16;  // machines in a line that the router makes: each one more is one more that can leave
/** People that a line takes: all those it gives CALM of its speed to, as long as their words fit. */
export function takesIn(ai, crew, place = PLACES.city) {
  const one = line(ai, crew, place, 1); if (!one) return 0;
  let lo = 1, hi = Math.max(1, one.room);
  while (lo < hi) { const mid = Math.ceil((lo + hi) / 2); if (line(ai, crew, place, mid).each >= CALM * one.each) lo = mid; else hi = mid - 1; }
  return lo;
}
const known = new Map();
/** For each kind of machine, the lines that hold this AI: how many machines, how many people. */
function choices(ai) {
  if (!known.has(ai)) known.set(ai, Object.entries(KINDS).map(([kind, m]) => {
    const some = []; for (let n = 1; n <= MOST; n++) { const crew = Array(n).fill(m), people = takesIn(ai, crew); if (people) some.push({kind, n, people, alone: line(ai, crew, PLACES.city, 1).each}); }
    return some;
  }).filter((some) => some.length));
  return known.get(ai);
}
/** What the router makes for so many people: the smallest machines that are fast enough, else the fastest, and the fewest of them. */
export function router(ai, people) {
  const all = choices(ai), fast = (some) => Math.max(...some.map((c) => c.alone)), kind = all.find((some) => fast(some) >= GOOD) ?? all.reduce((a, b) => fast(b) > fast(a) ? b : a);
  const able = kind.filter((c) => c.alone >= Math.min(GOOD, fast(kind) * CALM)), machines = (c) => Math.ceil(people / c.people) * c.n;
  return able.reduce((a, b) => machines(b) < machines(a) ? b : a);
}
/** All these people, on as many lines like this one as they need. */
export function network(ai, crew, people) {
  const most = takesIn(ai, crew); if (!most) return null;
  const lines = Math.ceil(people / most), one = line(ai, crew, PLACES.city, people / lines);
  return {...one, most, lines, machines: lines * crew.length, total: one.each * people};
}

const DESK = 100;  // GB/s: the ordinary memory of a computer, around its card. Two bars of DDR5 give 90, a card's share of a large server 130
/** One machine without BLIN. all: its tokens per second. pass: ms of a pass. waits: those that its card spends waiting for the ordinary memory. Each machine is alone with the whole AI and its share of the crowd. What its card cannot hold is in the ordinary
 * memory of its computer. We suppose the best for it: that memory is large enough, its processor computes as fast as the card, and nothing crosses a network. */
export function lonely(ai, m, people) {
  const over = Math.max(0, ai.experts + ai.rest + ai.state * people - m.lends), far = Math.min(1, over / ai.experts), stays = Math.max(0, over - ai.experts);  // the experts leave the card first: a word wakes few of them
  const slow = 1000 / (DESK * READS) - 1000 / (m.gbs * READS), late = (words) => ((reads(ai, words) - ai.rest) * far + stays) * slow, ms = (words) => takes(ai, m, words) + late(words);
  const all = ([sent, kept]) => {
    const during = (f) => f(people * sent) + people * kept * f(QUESTION) / QUESTION, pass = during(ms) + FIXED;
    return {all: 1000 * kept * people / pass, pass, waits: during(late)};
  };
  return [[1, 1], ...(ai.drafts ? [DRAFT] : [])].map(all).reduce((x, y) => y.all > x.all ? y : x);
}
/** The whole crowd on the machines of these lines, each on its own: for everyone. */
export const apart = (ai, crew, lines, people) => {
  const used = Math.min(people, crew.length * lines);  // a person asks one machine
  return crew.reduce((sum, m) => sum + lonely(ai, m, people / used).all, 0) / crew.length * used;
};
/** What the machines of these lines do with their time, on average, in shares of it: computes, waits for a memory that is too slow, or has nothing to do. */
export function time(ai, crew, net, people) {
  const used = Math.min(people, net.machines), mean = (f) => crew.reduce((sum, m, i) => sum + f(m, i), 0) / crew.length, works = mean((_, i) => net.works[i]);
  const late = mean((m) => { const one = lonely(ai, m, people / used); return one.waits / one.pass; }) * used / net.machines, busy = used / net.machines;
  return {alone: {works: busy - late, waits: late, idle: 1 - busy}, ours: {works, waits: 0, idle: 1 - works}};
}
