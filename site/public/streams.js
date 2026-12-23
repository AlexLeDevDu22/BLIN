// The currents of light of each scene. Each is written once, as fixed ways; the graphics card moves the lights along them (world.js).
import {GOLD, HIGH, KIND, clamp, lerp, mouth, rnd, smooth} from "./world.js";

const KINDS = Object.values(KIND), kindOf = (n) => KINDS[Math.floor(rnd(n) * 4)], mix = (a, b, k) => a.map((v, i) => lerp(v, b[i], k));
// a stream of the first scene: the angle where it enters the ring, and where it begins on the plain
const RIVERS = [[1.66, -84, -26], [1.52, -74, 14], [1.34, -46, 44], [1.08, -2, 52], [0.78, 46, 44], [0.46, 78, 8]];

export const MOUTHS = RIVERS.map(([angle]) => mouth(angle).at);
/** Writes them all: "streams" and "current" (the ring), "town" (the machines to the tower), "links" (the neighbours on the globe). */
export function streams(world, small) {
  // the machines of the plain meet in a few streams, which enter the ring: all go the same way, and there they are one current
  const many = small ? 8 : 13, steps = 22, machines = [...Array(700).keys()].map((i) => world.town(i));
  world.flow("streams", RIVERS.flatMap(([angle, x, z], r) => {
    const {at, way} = mouth(angle), p0 = [x, 0.4, z], p2 = at.map((v, i) => v - way[i] * 22), p1 = mix(p0, p2, 0.45), taken = new Set();
    p2[1] = Math.max(0.6, p2[1]); p1[1] = 0.4;
    const river = (f) => { const g = 1 - f; return p0.map((v, i) => g ** 3 * v + 3 * g * g * f * p1[i] + 3 * g * f * f * p2[i] + f ** 3 * at[i]); };
    return [...Array(many).keys()].map((m) => {  // each machine reaches the stream a little further on
      const from = m / many * 0.5, start = river(from), seat = [start[0] + (rnd(r * 31 + m * 7.7) - 0.5) * 46, start[2] + (rnd(r * 17 + m * 3.1) - 0.5) * 46];
      let best = 0, least = 1e9; machines.forEach((p, i) => { const d = Math.hypot(p[0] - seat[0], p[2] - seat[1]); if (!taken.has(i) && d < least) { least = d; best = i; } }); taken.add(best);
      const off = machines[best].map((v, i) => v - start[i]), side = [(rnd(m * 5.1 + r) - 0.5) * 1.1, (rnd(m * 9.7 + r) - 0.2) * 0.9, 0], kind = kindOf(r * 13 + m * 2.3);
      const points = [...Array(steps + 1).keys()].map((j) => { const f = j / steps, p = river(lerp(from, 1, f)), k = 1 - smooth(clamp(f / 0.55)); return p.map((v, i) => v + off[i] * k + side[i] * (1 - f ** 3)); });
      return {points, color: (f) => [...mix(kind, GOLD, smooth(clamp(f * 1.5 - 0.5))), Math.min(1, f * 4)], speed: 9, gap: 26, tail: 4, thread: 0.16, width: 0.42, seed: rnd(m * 3.9 + r * 7)};  // many colours leave, one arrives
    });
  }));
  // in the ring, points are (angle round it, angle round the rope, distance): 8 strands, and every light at the same speed
  world.flow("current", [...Array(8).keys()].map((s) => ({points: [...Array(161).keys()].map((j) => [-j / 160 * 2 * Math.PI, (s + 0.5) / 4 * Math.PI, 3.5]), color: () => [...GOLD, 1], speed: 9 / 28, gap: 2 * Math.PI / 9, tail: 0.09, thread: 0.1, width: 0.55, seed: s * 0.37})), "ring");
  world.flow("town", machines.slice(0, 110).map(([x, , z], i) => {  // along the streets, then up the tower
    const gx = Math.sign(x) * 4.4, gz = Math.sign(z) * 4.4, up = 6 + rnd(i * 4.4) * (HIGH - 7), long = Math.abs(x - gx) + Math.abs(z - gz) + up;
    return {points: [[x, 0.25, z], [gx, 0.25, z], [gx, 0.25, gz], [gx, up, gz]], color: () => [...kindOf(i * 3.1), 1], speed: 15, gap: long + 30, tail: 2.6, width: 0.3, seed: rnd(i * 8.8)};
  }));
  world.flow("links", world.chains.map((chain, c) => ({  // arcs from neighbour to neighbour, on a globe of this size
    points: chain.slice(1).flatMap((b, i) => {
      const a = chain[i], mid = a.map((v, j) => v + b[j]), l = Math.hypot(...mid), top = 1.02 + Math.hypot(...a.map((v, j) => v - b[j])) * 0.3;
      return [0, 1, 2, 3, 4, 5].slice(i ? 1 : 0).map((j) => { const f = j / 5; return a.map((v, x) => ((1 - f) ** 2 * v * 1.01 + 2 * f * (1 - f) * mid[x] / l * top + f * f * b[x] * 1.01) * world.R); });
    }), color: () => [...GOLD, 1], speed: 1.6 + rnd(c), gap: 11, tail: 1.1, thread: 0.5, width: 0.13, seed: rnd(c * 5)})), "globe");
}
