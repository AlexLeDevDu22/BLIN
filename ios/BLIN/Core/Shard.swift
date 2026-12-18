import BlinEngine
import Foundation

/// The layers this phone holds in memory, and how to run them. One call at a time, on a thread of its own:
/// a call takes milliseconds to seconds, too long for Swift's shared threads.
final class Shard: @unchecked Sendable {
    private static let queue = DispatchQueue(label: "blin.engine", qos: .userInitiated)
    private let engine: OpaquePointer
    let info: blin_info
    let slots: Int

    private init(engine: OpaquePointer, slots: Int) {
        self.engine = engine
        self.slots = slots
        info = blin_get_info(engine)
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
            guard let e = blin_open(file.path, Int32(l0), Int32(l1), Int32(context), gpu, 2, Int32(slots), 0)
            else { throw Failure("The engine could not load these layers.") }
            return Shard(engine: e, slots: slots)
        }
    }

    /// Runs one frame: token ids for the first layers, hidden states for the others, as the validator sends them.
    func forward(_ x: Data, sequence: Int, position: Int, count n: Int, out: Character, half: Bool) async throws -> Data {
        try await Self.run { [self] in
            guard n > 0, x.count == n * (info.first != 0 ? 4 : Int(info.n_embd) * (half ? 2 : 4)), let o = out.asciiValue
            else { throw Failure("bad frame") }
            var result: UnsafePointer<Float>?
            var size = 0
            let error: UnsafePointer<CChar>? = x.withUnsafeBytes { raw in
                if info.first != 0 {
                    let tokens = raw.loadArray(Int32.self)
                    return blin_forward(engine, Int32(sequence), Int32(position), Int32(n), tokens, nil, CChar(o), &result, &size)
                }
                let states = half ? raw.loadArray(Float16.self).map { Float($0) } : raw.loadArray(Float.self)
                return blin_forward(engine, Int32(sequence), Int32(position), Int32(n), nil, states, CChar(o), &result, &size)
            }
            if let error { throw Failure(String(cString: error)) }
            let y = UnsafeBufferPointer(start: result, count: size)
            return half && out == "h" ? y.map { Float16($0) }.withUnsafeBytes { Data($0) } : Data(buffer: y)
        }
    }

    func reset(_ sequence: Int) async throws {
        _ = try await Self.run { [self] in blin_trim(engine, Int32(sequence), -1) }
    }

    /// This shard's speed alone, in ms per token.
    func benchmark() async throws -> Double {
        let first = info.first != 0, out: Character = info.last != 0 ? "k" : "h"
        func zeros(_ n: Int) -> Data { Data(count: n * (first ? 4 : Int(info.n_embd) * 4)) }
        _ = try await forward(zeros(8), sequence: 0, position: 0, count: 8, out: out, half: false)
        let start = ContinuousClock.now
        for i in 0..<16 { _ = try await forward(zeros(1), sequence: 0, position: 8 + i, count: 1, out: out, half: false) }
        let spent = ContinuousClock.now - start
        try await reset(0)
        return spent / .milliseconds(16)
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
