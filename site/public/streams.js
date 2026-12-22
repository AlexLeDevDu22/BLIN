// The first scene: streams of light leave machines everywhere on the plain, meet, and enter the ring. All go the same way: there,
// they are one current.
import {GOLD, KIND, clamp, lerp, mouth, rnd, rope, smooth} from "./world.js";

const IVORY = [0.96, 0.92, 0.85], STEPS = 26, KINDS = Object.values(KIND);
// a stream: the angle where it enters the ring, and where it begins on the plain
const RIVERS = [[1.66, -84, -26], [1.52, -74, 14], [1.34, -46, 44], [1.08, -2, 52], [0.78, 46, 44], [0.46, 78, 8]];
const mix = (a, b, k) => a.map((v, i) => lerp(v, b[i], k));

export function streams(world, small) {
  const paths = [], machines = [...Array(700).keys()].map((i) => world.town(i));
  for (const [r, [angle, x, z]] of RIVERS.entries()) {
    const {at, way} = mouth(angle), p0 = [x, 0.4, z], p2 = at.map((v, i) => v - way[i] * 22), p1 = mix(p0, p2, 0.45);
    p2[1] = Math.max(0.6, p2[1]); p1[1] = 0.4;
    const river = (f) => { const g = 1 - f; return p0.map((v, i) => g ** 3 * v + 3 * g * g * f * p1[i] + 3 * g * f * f * p2[i] + f ** 3 * at[i]); };
    const taken = new Set();
    for (let m = 0; m < (small ? 8 : 15); m++) {  // each machine reaches the stream a little further on
      const from = m / (small ? 8 : 15) * 0.5, meet = river(from + 0.1), seat = [(rnd(r * 31 + m * 7.7) - 0.5) * 46, (rnd(r * 17 + m * 3.1) - 0.5) * 46];
      let best = 0, least = 1e9;
      machines.forEach((p, i) => { const d = Math.hypot(p[0] - river(from)[0] - seat[0], p[2] - river(from)[2] - seat[1]); if (!taken.has(i) && d < least) { least = d; best = i; } });
      taken.add(best);
      const foot = machines[best], start = river(from), off = [foot[0] - start[0], foot[1] - start[1], foot[2] - start[2]], side = [(rnd(m * 5.1 + r) - 0.5) * 1.1, (rnd(m * 9.7 + r) - 0.2) * 0.9];
      const points = [], kind = KINDS[Math.floor(rnd(r * 13 + m * 2.3) * 4)];
      for (let j = 0; j <= STEPS; j++) { const f = j / STEPS, p = river(lerp(from, 1, f)), k = 1 - smooth(clamp(f / 0.55)), near = 1 - f ** 3; points.push([p[0] + off[0] * k + side[0] * near, p[1] + off[1] * k + side[1] * near, p[2] + off[2] * k]); }
      const long = [0]; for (let j = 1; j <= STEPS; j++) long.push(long[j - 1] + Math.hypot(...points[j].map((v, i) => v - points[j - 1][i])));
      paths.push({points, long, kind, seed: rnd(m * 3.9 + r * 7), meet});
    }
  }
  const mouths = RIVERS.map(([a]) => mouth(a).at), SPEED = 9, GAP = 13;
  return (k) => {
    const t = world.time;
    for (const {points, long, kind, seed} of paths) {
      const tone = (f) => mix(kind, GOLD, smooth(clamp(f * 1.5 - 0.5)));  // many colours leave, one arrives
      for (let j = 1; j <= STEPS; j++) world.wire(points[j - 1], points[j], tone(j / STEPS), 0.2 * k * Math.min(1, j / 5));
      const all = long[STEPS];
      for (let head = (t * SPEED + seed * GAP) % GAP; head < all + 1; head += GAP) for (let q = 0; q < 6; q++) {
        const d = head - q * 0.42; if (d < 0 || d > all) continue;
        let j = 1; while (long[j] < d) j++;
        const p = mix(points[j - 1], points[j], (d - long[j - 1]) / (long[j] - long[j - 1])), f = d / all;
        world.spark(p, (1.05 - q * 0.12), q ? tone(f) : mix(IVORY, GOLD, f), k * (1 - q / 6) * 0.85);
      }
    }
    for (const m of mouths) world.spark(m, 5, GOLD, 0.35 * k);
    const turn = t * SPEED / 28;  // the current: every light at the same speed, along the strands
    for (let s = 0; s < 8; s++) for (let j = 0; j < 11; j++) for (let q = 0; q < 7; q++) {
      const a = (j + s * 0.37) / 11 * 2 * Math.PI - turn + q * 0.022;
      world.spark(rope(a, (s + 0.5) / 4 * Math.PI, 3.5, t), 1.5 - q * 0.15, q ? GOLD : IVORY, k * (1 - q / 7) * 0.9);
    }
  };
}
