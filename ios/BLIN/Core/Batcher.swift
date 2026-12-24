import BlinEngine
import Foundation

/// Which of the frames that wait are computed next. Short passes (a token and its drafts) are computed together, in the groups
/// that take the least time; pieces of prompts take turns with them. The same choice as Batcher in blin/worker.py.
struct Batcher {
    private let ms: [[Double]]  // time of a group: [sequences - 1][tokens of each]
    private var read = false    // whether it has just read a piece of prompt
    private static let longest = Int(BLIN_MAX_DRAFT) + 1

    init(layers: Int, last: Bool, slots: Int) {
        let times = Timing.gpu
        ms = (1...max(slots, 1)).map { b in (0...Self.longest).map { times.pass(layers: layers, tokens: $0, sequences: b, last: last) } }
    }

    /// Removes the next frames to compute from `waiting`, the oldest first, and returns them.
    mutating func take(_ waiting: inout [Frame]) -> [Frame] {
        func size(_ i: Int) -> Int { waiting[i]["n"] ?? 0 }
        func forward(_ i: Int) -> Bool { waiting[i]["op"] == "forward" }
        var short: [Int] = [], seen: Set<Int> = []
        if waiting[0]["batch"] == true {
            for i in waiting.indices {
                let sequence = waiting[i]["seq"] ?? -1
                if !forward(i) || seen.contains(sequence) {  // what follows depends on it
                    if !forward(i), waiting[i]["op"] != "reset" { break }
                } else if size(i) <= Self.longest {
                    short.append(i)
                }
                seen.insert(sequence)
            }
        }
        guard let oldest = short.first, oldest == 0 || read else {
            read = forward(0) && size(0) > Self.longest
            return [waiting.removeFirst()]
        }
        read = false
        let by = short.prefix(ms.count).sorted { (size($0), $0) < (size($1), $1) }
        var best = [(0.0, 0)]  // the least time for the i shortest ones, and where the last group starts
        for i in 1...by.count { best.append((0..<i).map { (best[$0].0 + ms[i - $0 - 1][size(by[i - 1])], $0) }.min { $0 < $1 }!) }
        var end = by.count
        while !by[best[end].1..<end].contains(oldest) { end = best[end].1 }
        let group = by[best[end].1..<end], frames = group.map { waiting[$0] }
        for i in group.sorted(by: >) { waiting.remove(at: i) }
        return frames
    }
}

/// How long a pass takes on an Apple GPU, measured on an M5 (blin/calibration/gpu.json, read as blin/timing.py does). An older
/// chip is slower by about the same factor everywhere, and only the comparison of two groups matters here.
struct Timing: Sendable {
    static let gpu = Timing()
    private let layer: [Int: [Int: Double]]  // sequences in the pass -> tokens of each -> ms
    private let base, head, draft: [Int: Double]

    private init() {
        struct File: Decodable { let layer_ms, base_ms, batch_ms, head_ms, draft_ms: [String: Double] }
        let file = try! JSONDecoder().decode(File.self, from: Data(contentsOf: Bundle.main.url(forResource: "gpu", withExtension: "json")!))
        func points(_ d: [String: Double]) -> [Int: Double] { Dictionary(uniqueKeysWithValues: d.map { (Int($0)!, $1) }) }
        var layer = [1: points(file.layer_ms)]
        for (key, ms) in file.batch_ms {
            let size = key.split(separator: "x").map { Int($0)! }
            layer[size[0], default: [:]][size[1]] = ms
        }
        (self.layer, base, head, draft) = (layer, points(file.base_ms), points(file.head_ms), points(file.draft_ms))
    }

    /// Straight lines between the measured sizes. Beyond them, the slope from the first to the last.
    private static func grid(_ points: [Int: Double], _ v: Int) -> Double {
        let sizes = points.keys.sorted(), first = sizes[0], last = sizes[sizes.count - 1]
        if v <= first { return points[first]! }
        if v > last { return points[last]! + (points[last]! - points[first]!) / Double(max(last - first, 1)) * Double(v - last) }
        let i = sizes.firstIndex { $0 >= v }!, a = sizes[i - 1], b = sizes[i]
        return points[a]! + (points[b]! - points[a]!) * Double(v - a) / Double(b - a)
    }

    private func layer(_ n: Int, _ b: Int) -> Double {
        if let points = layer[b], n <= points.keys.max()! { return Self.grid(points, n) }
        if b == 1 || n > layer[2]!.keys.max()! { return Self.grid(layer[1]!, n * b) }  // long texts: only the number of tokens counts
        return Self.grid(layer.mapValues { Self.grid($0, n) }, b)
    }

    /// The last part of the model also scores every token and drafts twice for each sequence.
    func pass(layers: Int, tokens n: Int, sequences b: Int, last: Bool) -> Double {
        Double(layers) * layer(n, b) + Self.grid(base, n) + (last ? (n > 0 ? Self.grid(head, n * b) : 0) + 2 * Self.grid(draft, b) : 0)
    }
}
