import SwiftUI

/// One copy of the model, as it is spread over the devices of a line.
struct Lane: Equatable {
    struct Piece: Equatable { let uid: Int?; let l0, l1: Int; let ready: Bool }
    let pieces: [Piece]
    let layers: Int
    var uids: [Int?] { pieces.map(\.uid) }
}

/// The tokens on their way through a lane. The drawing is a pure function of them and of the time.
@MainActor final class Sparks {
    struct Spark {
        let start: Date, duration: Double, shares: [(net: Double, work: Double)], strong, mine: Bool, seed: Double
    }
    private(set) var list: [Spark] = []

    /// `hops`: the time each device took, network and work. Shown three times slower, or the eye would miss it.
    func add(_ hops: [(net: Double, work: Double)], strong: Bool, mine: Bool = false) {
        let total = max(hops.reduce(0) { $0 + $1.net + $1.work }, 0.1), now = Date.now
        list.removeAll { now.timeIntervalSince($0.start) > $0.duration + 1.2 }
        guard list.count < 24 else { return }
        list.append(Spark(start: now, duration: min(max(total * 3 / 1000, 0.45), 1.2),
                          shares: hops.map { (max($0.net, 0) * 0.5 / total, $0.work / total) }, strong: strong, mine: mine, seed: .random(in: 0..<99)))
    }
}

/// The model drawn as glass: a standing plate of neurons per layer, in the colour of the device that holds it, a thicker
/// block for the output, and golden rings for the validator, which every hand-off goes through.
struct StageView: View {
    enum Style { case line, mine }  // a whole line, or one device's layers up close with the others running off screen
    let lane: Lane
    var sparks: Sparks?
    var style = Style.line
    var mine: Int?
    var filled = 1.0     // how much of this device's layers is downloaded
    var spread = 1.0     // 0: the whole model, in one piece
    @Environment(\.accessibilityReduceMotion) private var calm
    @Environment(\.scenePhase) private var scene
    @State private var visible = true

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: calm || scene != .active || !visible)) { time in
            Canvas(rendersAsynchronously: true) { g, size in draw(g, size, calm ? .distantPast : time.date) }
        }
        .onScrollVisibilityChange(threshold: 0.05) { visible = $0 }
        .accessibilityElement().accessibilityLabel("The model, layer by layer").accessibilityValue(summary)
    }
    private var summary: String { lane.pieces.map { "\(($0.l1 - $0.l0).layers)" }.joined(separator: ", then ") }

    private static let head = 2.1  // the output block, in plate widths
    private struct Plate { let x, u: Double; let layer, piece: Int; let color: Color; let ghost, head: Bool; let at: Double }

    private func layout(_ size: CGSize) -> (plates: [Plate], gates: [Double], ph: Double) {
        let n = lane.layers, units = lane.pieces.map { Double($0.l1 - $0.l0) + ($0.l1 == n ? Self.head : 0) }, total = units.reduce(0, +)
        let gap: Double, u: Double
        var x: Double
        let me = lane.pieces.firstIndex { $0.uid == mine && mine != nil }
        if style == .mine, let me {
            gap = 46
            u = min(max((size.width * 0.64) / units[me], 9), 34)
            x = size.width / 2 - units[me] * u / 2 - units[..<me].reduce(0, +) * u - gap * Double(me + 1)
        } else {
            gap = min(max(size.width * 0.062, 16), 40) * spread
            u = min((size.width - 26 - gap * Double(units.count + 1)) / total, 40)
            x = (size.width - total * u - gap * Double(units.count + 1)) / 2
        }
        var plates: [Plate] = [], gates = [x + (style == .mine ? gap / 2 : 2)]
        for (j, p) in lane.pieces.enumerated() {
            x += gap
            let color = Color.device(p.uid).mix(with: .ivory, by: 1 - spread)
            for i in p.l0...(p.l1 == n ? n : p.l1 - 1) {
                let w = i == n ? Self.head : 1, done = Double(i - p.l0) + w / 2
                plates.append(Plate(x: x + done * u, u: u, layer: i, piece: j, color: color, ghost: style == .mine && j != me || !p.ready, head: i == n, at: done / units[j]))
            }
            x += units[j] * u
            gates.append(x + (j < units.count - 1 || style == .mine ? gap / 2 : gap - 2))
        }
        return (plates, gates, min(size.height * 0.72, style == .mine ? 230 : 130))
    }

    private static func noise(_ a: Double, _ b: Int) -> Double {
        let v = sin(a * 127.1 + Double(b) * 311.7) * 43758.5453
        return v - v.rounded(.down)
    }

    private func draw(_ g: GraphicsContext, _ size: CGSize, _ now: Date) {
        let (plates, gates, ph) = layout(size), cy = size.height / 2, m = lane.pieces.count
        guard let first = plates.first else { return }
        let pw = min(ph * 0.36, max(first.u * 2.6, 22)), sy = pw * 0.36
        // ---- where each token is: for each device, when it enters and leaves its layers (0...1 of the trip)
        var trips: [(spark: Sparks.Spark, age: Double, windows: [(Double, Double)])] = []
        for s in sparks?.list ?? [] where s.shares.count == m {
            let total = s.shares.reduce(0) { $0 + $1.net + $1.work }
            var t = 0.0, windows: [(Double, Double)] = []
            for p in s.shares { windows.append(((t + p.net) / total, (t + p.net + p.work) / total)); t += p.net + p.work }
            trips.append((s, now.timeIntervalSince(s.start) / s.duration, windows))
        }
        for p in plates where p.x > -60 && p.x < size.width + 60 {
            var lit = 0.0, wave = 9.0, seed = 0.0
            for t in trips {
                let w = t.windows[p.piece], age = (t.age - (w.0 + (w.1 - w.0) * p.at)) * t.spark.duration
                guard age >= 0 else { continue }
                let k = exp(-age / 0.26) * (t.spark.strong ? 1 : 0.4)
                if k > lit { (lit, wave, seed) = (k, t.spark.strong ? age * 3.2 : 9, t.spark.seed + Double(p.layer)) }
            }
            plate(g, p, ph, pw, sy, cy, lit < 0.02 ? 0 : lit, wave, seed)
        }
        for (j, x) in gates.enumerated() where spread > 0.2 && x > -40 && x < size.width + 40 {
            let hit = trips.map { t -> Double in
                let age = (t.age - (j < m ? (j > 0 ? t.windows[j - 1].1 : 0) : t.windows[m - 1].1)) * t.spark.duration
                return age < 0 ? 0 : exp(-age / 0.2) * (t.spark.strong ? 1 : 0.5)
            }.max() ?? 0
            ring(g, x, cy, ph, hit, (spread - 0.2) / 0.8)
        }
        for t in trips where t.age >= 0 && t.age < 1 {
            var x = gates[0]
            for (j, w) in t.windows.enumerated() where t.age >= w.0 { x = gates[j] + (gates[j + 1] - gates[j]) * min((t.age - w.0) / max(w.1 - w.0, 0.001), 1) }
            spark(g, x, cy, t.spark.mine ? .gold : .ivory, (t.spark.strong ? 1 : 0.5) * min(1, (1 - t.age) * 9))
        }
    }

    private func plate(_ g: GraphicsContext, _ p: Plate, _ ph: Double, _ pw: Double, _ sy: Double, _ cy: Double, _ lit: Double, _ wave: Double, _ seed: Double) {
        var g = g
        let th = p.head ? p.u * (Self.head - 0.5) : max(p.u * 0.13, 1.6), x = p.x - pw / 2 + (p.head ? th / 2 : 0), t = cy - ph / 2 + sy / 2
        let face = Path { $0.addLines([CGPoint(x: x, y: t), CGPoint(x: x + pw, y: t - sy), CGPoint(x: x + pw, y: t - sy + ph), CGPoint(x: x, y: t + ph)]); $0.closeSubpath() }
        let hot = p.color.mix(with: .white, by: 0.35), full = p.ghost ? 0 : filled
        g.opacity = p.ghost ? 0.34 : 1
        if full < 1 {  // the layer is not here yet: its outline, and what has been downloaded so far
            g.stroke(face, with: .color(p.color.opacity(0.75)), style: StrokeStyle(lineWidth: 0.8, dash: [3, 4]))
            g.clip(to: Path(CGRect(x: x - th - 2, y: t - sy + (ph + sy) * (1 - full), width: pw + th + 4, height: (ph + sy) * full + 2)))
        }
        guard full > 0 else { return }
        g.fill(face, with: .linearGradient(Gradient(colors: [p.color.opacity(0.13 + lit * 0.3), p.color.opacity(0.4 + lit * 0.35)]), startPoint: CGPoint(x: x, y: t + ph), endPoint: CGPoint(x: x + pw, y: t - sy)))
        g.fill(Path(CGRect(x: x - th, y: t, width: th, height: ph)), with: .color(hot.mix(with: .white, by: lit * 0.7).opacity(p.head ? 0.55 + lit * 0.3 : 0.85)))
        g.stroke(face, with: .color(hot.opacity(0.5 + lit * 0.4)), lineWidth: 0.8)
        if p.head {
            g.draw(Text("Aa").font(.sign(min(th * 0.6, 22))).foregroundStyle(.white), at: CGPoint(x: x - th / 2, y: t + ph / 2))
            return
        }
        let cols = p.u < 12 ? 2 : 3, rows = min(max(Int(ph / 17), 3), 10), r = min(max(ph / 110, 0.8), 1.8)
        var asleep = Path(), awake: [(CGPoint, Double)] = []
        for i in 0..<cols { for j in 0..<rows {
            let a = (Double(i) + 0.5) / Double(cols), b = (Double(j) + 0.5) / Double(rows), at = CGPoint(x: x + a * pw, y: t - a * sy + b * ph)
            let on = lit > 0.3 && wave < 8 ? min(Self.noise(seed, i * 20 + j) * 1.3, 1) * min(max((wave - hypot((a - 0.5) * 0.5, b - 0.5) * 2) * 5, 0), 1) * lit : 0
            if on > 0.12 { awake.append((at, on)) } else { asleep.addEllipse(in: CGRect(x: at.x - r, y: at.y - r, width: 2 * r, height: 2 * r)) }
        } }
        g.fill(asleep, with: .color(hot.opacity(0.5)))
        g.blendMode = .plusLighter
        for (at, on) in awake {
            let s = r * (3 + on * 4)
            g.fill(Path(ellipseIn: CGRect(x: at.x - s, y: at.y - s, width: 2 * s, height: 2 * s)), with: .radialGradient(Gradient(colors: [.white.opacity(on), p.color.opacity(on * 0.5), .clear]), center: at, startRadius: 0, endRadius: s))
        }
        if wave < 1.3 {
            let front = Path { path in
                for i in 0...20 {
                    let q = Double(i) / 10 * .pi, a = 0.5 + cos(q) * wave, b = 0.5 + sin(q) * wave * 0.5, at = CGPoint(x: x + a * pw, y: t - a * sy + b * ph)
                    if i == 0 { path.move(to: at) } else { path.addLine(to: at) }
                }
            }
            g.clip(to: face)
            g.stroke(front, with: .color(.white.opacity(0.5 * lit * (1.3 - wave))), lineWidth: 1.4)
        }
    }

    private func ring(_ g: GraphicsContext, _ x: Double, _ cy: Double, _ ph: Double, _ on: Double, _ alpha: Double) {
        var g = g
        g.opacity = alpha
        let ry = min(max(ph * 0.3, 12), 58) * (1 + on * 0.1), rx = ry * 0.4, seal = min(max(ry * 0.22, 4.5), 11) * (1 + on * 0.25)
        func oval(_ k: Double) -> Path { Path(ellipseIn: CGRect(x: x - rx * k, y: cy - ry * k, width: 2 * rx * k, height: 2 * ry * k)) }
        g.fill(oval(1), with: .color(.gold.opacity(0.4 * on)))
        g.stroke(oval(1), with: .color(.gold.opacity(0.2 + on * 0.5)), lineWidth: 4 + on * 4)
        g.stroke(oval(1), with: .color(.gold.mix(with: .white, by: 0.2 + on * 0.5)), lineWidth: 1.6)
        g.stroke(oval(0.74), with: .color(.gold.opacity(0.45)), lineWidth: 0.8)
        let y = cy - ry
        g.fill(Path(ellipseIn: CGRect(x: x - seal, y: y - seal, width: 2 * seal, height: 2 * seal)), with: .color(.gold.mix(with: .white, by: on * 0.5)))
        g.stroke(Path { $0.move(to: CGPoint(x: x - seal * 0.42, y: y)); $0.addLine(to: CGPoint(x: x - seal * 0.1, y: y + seal * 0.34)); $0.addLine(to: CGPoint(x: x + seal * 0.44, y: y - seal * 0.32)) },
                 with: .color(.ink), style: StrokeStyle(lineWidth: seal * 0.26, lineCap: .round, lineJoin: .round))
    }

    private func spark(_ g: GraphicsContext, _ x: Double, _ y: Double, _ c: Color, _ k: Double) {
        var g = g
        g.blendMode = .plusLighter
        g.fill(Path(CGRect(x: x - 80, y: y - 1.2, width: 80, height: 2.4)), with: .linearGradient(Gradient(colors: [.clear, c.opacity(0.8 * k)]), startPoint: CGPoint(x: x - 80, y: y), endPoint: CGPoint(x: x, y: y)))
        let r = 18 + 12 * k
        g.fill(Path(ellipseIn: CGRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r)), with: .radialGradient(Gradient(stops: [.init(color: .white.opacity(k), location: 0), .init(color: c.opacity(0.6 * k), location: 0.18), .init(color: c.opacity(0.14 * k), location: 0.5), .init(color: .clear, location: 1)]), center: CGPoint(x: x, y: y), startRadius: 0, endRadius: r))
    }
}
