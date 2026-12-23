import BlinEngine
import Foundation

/// The layers this phone holds in memory, and how to run them. One call at a time, on a thread of its own:
/// a call takes milliseconds to seconds, too long for Swift's shared threads.
final class Shard: @unchecked Sendable {
    private static let queue = DispatchQueue(label: "blin.engine", qos: .userInitiated)
    /// The last part of the model drafts among the first tokens of the vocabulary, the most frequent ones (blin/engines.py).
    private static let draftVocabulary: Int32 = 32768
    private let engine: OpaquePointer
    let info: blin_info
    let slots: Int
    let takes: [Part], gives: [Part]  // from the devices before this one, to those after it

    private init(engine: OpaquePointer, slots: Int) {
        self.engine = engine
        self.slots = slots
        info = blin_get_info(engine)
        (takes, gives) = (Part.all(of: engine, given: false), Part.all(of: engine, given: true))
    }
    deinit {
        let e = UInt(bitPattern: engine)
        Self.queue.async { blin_close(OpaquePointer(bitPattern: e)) }
    }

    static func run<T: Sendable>(_ work: @escaping @Sendable () throws -> T) async throws -> T {
        try await withCheckedThrowingContinuation { done in queue.async { done.resume(with: Result(catching: work)) } }
    }

    static func open(_ file: URL, _ l0: Int, _ l1: Int, context: Int, slots: Int) async throws -> Shard {
        #if targetEnvironment(simulator)
        let gpu: Int32 = 0  // the simulator's Metal lacks what the engine needs
        #else
        let gpu: Int32 = 99
        #endif
        return try await run {
            guard let e = blin_open(file.path, Int32(l0), Int32(l1), Int32(context), gpu, 2, Int32(slots), 0, draftVocabulary)
            else { throw Failure("The engine could not load these layers.") }
            return Shard(engine: e, slots: slots)
        }
    }

    /// What a frame "forward" asks for: token ids for the first layers, hidden states for the others, as the validator
    /// sends them. The last part of the model also checks drafts and proposes new ones (blin_engine.h).
    struct Job: Sendable {
        let sequence, position, count: Int
        let out: Character
        var numbers = Numbers.float32
        var check = 0, draft = 0
        var minP: Float = 0, step: Float = 0, temperature: Float = 0
        var seed: UInt64 = 0
        let payload: Data
    }

    /// Computes several sequences together: the weights are read from memory once for all of them.
    func run(_ jobs: [Job]) async throws -> [Result<Data, Failure>] {
        try await Self.run { [self] in
            let first = info.first != 0
            var tokens: [Int32] = [], states: [Float] = [], results = [Result<Data, Failure>](repeating: .failure(Failure("bad frame")), count: jobs.count)
            var work: [(index: Int, job: blin_job, tokens: Int?, states: Int?)] = []
            for (i, j) in jobs.enumerated() {
                let speculates = j.out == "s", ids = first || speculates ? 4 * j.count : 0, hidden = first ? 0 : j.count * j.numbers.bytes(takes)
                guard j.count > 0, j.payload.count == ids + hidden, let out = j.out.asciiValue else { continue }
                var b = blin_job()
                (b.seq, b.pos, b.n, b.out) = (Int32(j.sequence), Int32(j.position), Int32(j.count), CChar(out))
                (b.check, b.draft, b.min_p, b.step, b.temperature, b.seed) = (Int32(j.check), Int32(j.draft), j.minP, j.step, j.temperature, j.seed)
                work.append((i, b, ids > 0 ? tokens.count : nil, hidden > 0 ? states.count : nil))
                if hidden > 0 { states += j.numbers.read(j.payload.prefix(hidden), takes, count: j.count) }
                if ids > 0 { tokens += j.payload.suffix(ids).withUnsafeBytes { $0.loadArray(Int32.self) } }
            }
            tokens.withUnsafeBufferPointer { t in
                states.withUnsafeBufferPointer { s in
                    var batch = work.map { w in
                        var b = w.job
                        b.tok = w.tokens.map { t.baseAddress! + $0 }
                        b.emb = w.states.map { s.baseAddress! + $0 }
                        return b
                    }
                    blin_run(engine, &batch, Int32(batch.count))
                    for (w, b) in zip(work, batch) {
                        let y = UnsafeBufferPointer(start: b.y, count: b.n_y), hidden = jobs[w.index].out == "h"
                        results[w.index] = b.error.map { .failure(Failure(String(cString: $0))) } ?? .success(hidden ? jobs[w.index].numbers.write(y, gives) : Numbers.float32.write(y))
                    }
                }
            }
            return results
        }
    }

    func reset(_ sequence: Int) async throws {
        _ = try await Self.run { [self] in blin_trim(engine, Int32(sequence), -1) }
    }

    /// This shard's speed alone, in ms per token.
    func benchmark() async throws -> Double {
        let width = info.first != 0 ? 4 : Numbers.float32.bytes(takes), out: Character = info.last != 0 ? "k" : "h"
        func step(_ position: Int, _ n: Int) async throws {
            _ = try await run([Job(sequence: 0, position: position, count: n, out: out, payload: Data(count: n * width))])[0].get()
        }
        try await step(0, 8)
        let start = ContinuousClock.now
        for i in 0..<16 { try await step(8 + i, 1) }
        let spent = ContinuousClock.now - start
        try await reset(0)
        return spent / .milliseconds(16)
    }
}

/// Something that crosses the cut between two devices, under the name every device gives it: one vector for most models, several
/// for the largest ones (blin/wire.py).
struct Part: Sendable {
    let name: String, width: Int

    static func all(of engine: OpaquePointer, given: Bool) -> [Part] {
        var parts = [blin_part](repeating: blin_part(), count: Int(blin_parts(engine, given ? 1 : 0, nil, 0)))
        blin_parts(engine, given ? 1 : 0, &parts, Int32(parts.count))
        return parts.map { p in
            Part(name: withUnsafeBytes(of: p.name) { String(decoding: $0.prefix { $0 != 0 }, as: UTF8.self) }, width: Int(p.width))
        }
    }
}

/// How the numbers of a part travel. int8: each group of 32 values has its scale, and all the scales come first.
enum Numbers: String, Sendable {
    case float32, float16, int8
    static let group = 32

    /// The few numbers of a part that does not make groups of 32 travel as they are.
    private func of(_ part: Part) -> Numbers { part.width % Self.group == 0 ? self : .float32 }

    /// Bytes of all that goes with one token.
    func bytes(_ parts: [Part]) -> Int { parts.reduce(0) { $0 + of($1).bytes($1.width) } }

    /// The parts come one after the other, each for all the tokens; the engine wants all the numbers of a token together.
    func read(_ data: Data, _ parts: [Part], count n: Int) -> [Float] {
        if parts.count == 1 { return of(parts[0]).read(data, count: n * parts[0].width) }
        let row = parts.reduce(0) { $0 + $1.width }
        var out = [Float](repeating: 0, count: n * row), at = data.startIndex, column = 0
        for p in parts {
            let size = n * of(p).bytes(p.width), rows = of(p).read(data[at..<at + size], count: n * p.width)
            for i in 0..<n { out.replaceSubrange(i * row + column..<i * row + column + p.width, with: rows[i * p.width..<(i + 1) * p.width]) }
            (at, column) = (at + size, column + p.width)
        }
        return out
    }

    func write(_ y: UnsafeBufferPointer<Float>, _ parts: [Part]) -> Data {
        if parts.count == 1 { return of(parts[0]).write(y) }
        let row = parts.reduce(0) { $0 + $1.width }
        var out = Data(), column = 0
        for p in parts {
            let rows = stride(from: column, to: y.count, by: row).flatMap { y[$0..<$0 + p.width] }
            out += rows.withUnsafeBufferPointer { of(p).write($0) }
            column += p.width
        }
        return out
    }

    /// Bytes of so many numbers of one token.
    func bytes(_ width: Int) -> Int {
        switch self {
        case .float32: 4 * width
        case .float16: 2 * width
        case .int8: width + width / Self.group * 2
        }
    }

    func read(_ data: Data, count: Int) -> [Float] {
        data.withUnsafeBytes { raw in
            switch self {
            case .float32: return raw.loadArray(Float.self)
            case .float16: return raw.loadArray(Float16.self).map { Float($0) }
            case .int8:
                let groups = count / Self.group
                let scales = UnsafeRawBufferPointer(rebasing: raw[..<(2 * groups)]).loadArray(Float16.self)
                let values = UnsafeRawBufferPointer(rebasing: raw[(2 * groups)...]).bindMemory(to: Int8.self)
                return [Float](unsafeUninitializedCapacity: count) { out, n in
                    for g in 0..<groups {
                        let scale = Float(scales[g])
                        for i in g * Self.group..<(g + 1) * Self.group { out[i] = Float(values[i]) * scale }
                    }
                    n = count
                }
            }
        }
    }

    func write(_ y: UnsafeBufferPointer<Float>) -> Data {
        switch self {
        case .float32: return Data(buffer: y)
        case .float16: return y.map { Float16($0) }.withUnsafeBytes { Data($0) }
        case .int8:
            let groups = y.count / Self.group
            var out = Data(count: 2 * groups + y.count)
            out.withUnsafeMutableBytes { raw in
                let values = UnsafeMutableRawBufferPointer(rebasing: raw[(2 * groups)...]).bindMemory(to: Int8.self)
                for g in 0..<groups {
                    let these = UnsafeBufferPointer(rebasing: y[g * Self.group..<(g + 1) * Self.group])
                    // a value that is not finite leaves its mark on the scale: the validator refuses it
                    let most = these.reduce(Float(0)) { $1.isNaN || $0.isNaN ? .nan : max($0, abs($1)) }, scale = Float16(most / 127)
                    raw.storeBytes(of: scale, toByteOffset: 2 * g, as: Float16.self)
                    let by = max(Float(scale), 1e-7)
                    for (i, v) in these.enumerated() {
                        let q = (v / by).rounded(.toNearestOrEven)
                        values[g * Self.group + i] = q.isFinite ? Int8(max(-127, min(127, q))) : 0
                    }
                }
            }
            return out
        }
    }
}

extension UnsafeRawBufferPointer {
    /// A copy with the right alignment: the payload of a frame may start anywhere.
    func loadArray<T: BitwiseCopyable>(_: T.Type) -> [T] {
        [T](unsafeUninitializedCapacity: count / MemoryLayout<T>.stride) { buffer, n in
            UnsafeMutableRawBufferPointer(buffer).copyMemory(from: self)
            n = count / MemoryLayout<T>.stride
        }
    }
}
