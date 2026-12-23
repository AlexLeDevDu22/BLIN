// One small push of the wheel, of a finger or of a key takes the page to its next stop, and it never rests between two.

/** Reads a wheel or a trackpad: 1 or -1 at each push, 0 for the momentum that follows it. delta in pixels, t in milliseconds, stuck: the page was blocked just before. */
export function pushes() {
  let last = -1e4, since = 0, way = 0, speed = 0, peak = 0, low = 0, sum = 0, told = false;
  return (delta, t, stuck) => {
    const pause = Math.max(4, t - last), now = Math.abs(delta) / Math.min(100, pause), sign = Math.sign(delta); last = t;  // pixels per millisecond
    if (!sign || stuck) return 0;  // blocked, a page gets many movements in one: it would look like a push
    speed = pause > 140 ? now : speed + (now - speed) * (1 - Math.exp(-pause / 60));
    // momentum only slows down: if it speeds up, the fingers have pushed again. And a push that lasts goes on to the next stop
    const age = t - since, fell = low < peak * 0.75, again = fell ? age > 350 && speed > low * 1.6 + 0.1 : age > 1100;
    if (pause > 140 || sign !== way || again) { way = sign; since = t; peak = low = speed; sum = 0; told = false; }
    if (speed > peak) peak = low = speed; else low = Math.min(low, speed);
    sum += Math.abs(delta);
    return !told && sum >= 3 && (told = true) ? sign : 0;
  };
}

/** The way from stop to stop: a spring pulls the page to the last one asked for. pace(a, b): how quick, between two stops. */
export class Way {
  constructor(first, pace) { this.route = [first]; this.pace = pace; this.k = this.v = 0; }  // k: 0 to 1, from the first stop of the route to the second
  get to() { return this.route.at(-1); }
  get moving() { return this.route.length > 1; }
  go(stop) {
    if (stop === this.to) return false;
    const [a, b] = this.route;
    if (!this.moving) this.route = [a, stop];
    else if (stop === a) { this.route = [b, a]; this.k = 1 - this.k; this.v = -this.v; }  // back, before it has arrived
    else this.route = stop === b ? [a, b] : [a, b, stop];
    return true;
  }
  step(dt) {
    if (!this.moving) return;
    const w = this.pace(this.route[0], this.route[1]) * (this.route.length > 2 ? 1.5 : 1), end = this.route.length - 1, x = this.k - end, c = this.v + w * x, e = Math.exp(-w * dt);
    this.k = end + (x + c * dt) * e; this.v = (this.v - w * c * dt) * e;
    while (this.route.length > 2 && this.k >= 1) { this.route.shift(); this.k -= 1; }
    if (this.route.length === 2 && this.k > 0.9985) { this.route.shift(); this.k = this.v = 0; }
  }
}
