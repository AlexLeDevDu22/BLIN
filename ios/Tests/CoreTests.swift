import CryptoKit
import Foundation
import Testing
@testable import BLIN

struct CoreTests {
    /// Values computed with the Python SDK (bittensor 11) and hashlib.
    @Test func addressesMatchTheChain() {
        #expect(Blake2b.hash(Array("abc".utf8)).prefix(4) == [0xba, 0x80, 0xa5, 0x3f])
        #expect(SS58.encode(Data(0..<32)) == "5C4iA2und8WV6mbvTBYupm2eZwtxk3wCYUM2SFHXSyQuapGp")
        let owner = "5Hggmq8KdfgzPeL8Fke48z3QoTRh1AtRoBvqX4XUjLQmjvzf"
        #expect(SS58.decode(owner).map(SS58.encode) == owner)
        #expect(SS58.decode("5Hggmq8KdfgzPeL8Fke48z3QoTRh1AtRoBvqX4XUjLQmjvzg") == nil)
    }

    @Test func storageKeysMatchTheChain() {
        let owner = SS58.decode("5Hggmq8KdfgzPeL8Fke48z3QoTRh1AtRoBvqX4XUjLQmjvzf")!
        let key = Chain.twox128("Commitments") + Chain.twox128("CommitmentOf") + Data([0xdd, 0x02]) + Chain.twox64(owner) + owner
        #expect(key.hex == "ca407206ec1ab726b2636c4b145ac287419a60ae8b01e6dcaebd7317e43c69bfdd024fbfc94698481048f89e5aceaa88f1bf24226f3d0f6afe2912f8cd905b0aa221209fe463342ae45f")
    }

    @Test func commitmentsAreRead() {
        let text = "blin:https://example.org"
        #expect(Chain.commitment(Data(count: 12) + [4, UInt8(text.utf8.count + 1)] + Data(text.utf8)) == text)
        #expect(Chain.commitment(Data(count: 12) + [4, 60, 65]) == nil)
    }

    @Test func framesSurviveTheTrip() throws {
        let f = try Frame(try Frame(["op": "forward", "n": 3], Data([1, 2, 3])).packed())
        #expect(f["op"] == "forward" && f["n"] == 3 && Data(f.payload) == Data([1, 2, 3]))
        #expect(throws: (any Error).self) { try Frame(Data([255, 255, 0, 0, 1])) }
    }

    /// The same bytes as blin/wire.py.
    @Test func hiddenStatesTravelAsInTheClient() {
        let x: [Float] = (0..<64).map { i in
            let v = Float(i * 37 % 101 - 50) / 7
            return i < 32 ? v : v * 1e-3
        }
        func written(_ numbers: Numbers, _ x: [Float]) -> Data { x.withUnsafeBufferPointer { numbers.write($0) } }
        let y = written(.int8, x)
        #expect(y.hex == "332b9d0381df3d9af856b41270cd2b89e745a2005ebb1977d53390ee4caa0866c3217fdc3c96f656b0106fca2984e3439efd5db71777d1318beb4ba50565bf1f7fd93993")
        #expect(y.count == Numbers.int8.bytes(64))
        let back = Numbers.int8.read(y, count: 64)
        let some: [Float] = [-7.142974853515625, -1.856048583984375, -2.0247802734375, 0.0033080577850341797, -0.00600963830947876]
        #expect([0, 1, 31, 32, 63].map { back[$0] } == some)
        #expect(written(.float16, Array(x[..<4])).hex == "25c76ebfdb42b7c5")
        // a value that is not finite shows in the scale of its group, where the validator looks
        let broken: [Float] = Numbers.int8.read(written(.int8, [Float.nan] + x.dropFirst()), count: 64)
        #expect(broken[..<32].allSatisfy { $0.isNaN } && broken[32...].allSatisfy { $0.isFinite })

        // two parts of two tokens: one after the other on the wire, side by side for the engine
        let parts = [Part(name: "a", width: 64), Part(name: "b", width: 4)], rows: [Float] = (0..<136).map { Float($0 * 37 % 101 - 50) / 7 }
        let both = rows.withUnsafeBufferPointer { Numbers.int8.write($0, parts) }
        #expect(both.count == 2 * Numbers.int8.bytes(parts) && both.hex == "332b0e2b0e2b332b81df3d9af856b41270cd2b89e745a2005ebb1977d53390ee4caa0866c3217fdc3c96f656b0106fca2984e3439efd5db71777d1318beb4ba50565bf1f7fd939936dc72781e1419bfb5bb51575cf2f89e949a30362bd1d7cd73691f050aa0a6ac42481df3d9af856b41270cd2b89e745a2005ebb1977d53390ee4caa0866c3217f6edb36bf25499240254992c06edb363f000000c025495240b76dbbc0254912bf")
        let again = Numbers.int8.read(both, parts, count: 2)
        #expect(zip(again, rows).allSatisfy { abs($0 - $1) < 0.03 } && again[64..<68] == rows[64..<68] && again[132...] == rows[132...])
    }

    /// The same times as blin/timing.py, and the same groups as Batcher in blin/worker.py.
    @Test func passesAreGroupedAsInTheClient() throws {
        let times: [(Int, Int, Int, Bool, Double)] = [(7, 3, 4, true, 10.7725), (13, 1, 1, false, 3.3165), (5, 9, 8, true, 197.561), (24, 17, 2, true, 86.3223),
                                                      (3, 2, 5, false, 1.6375), (3, 12, 7, false, 4.04835)]
        for (layers, n, b, last, ms) in times { #expect(abs(Timing.gpu.pass(layers: layers, tokens: n, sequences: b, last: last) - ms) < 1e-6) }
        typealias Case = (layers: Int, last: Bool, slots: Int, frames: [(String, Int, Int)], groups: [[Int]])
        let cases: [Case] = [
            (7, true, 16, [("f", 0, 17), ("f", 1, 17), ("f", 2, 3), ("f", 3, 8), ("f", 4, 5), ("f", 5, 200), ("f", 6, 5)], [[0], [1], [2, 4, 6], [3], [5]]),
            (24, true, 4, [("f", 0, 17), ("f", 1, 3), ("f", 2, 5), ("f", 3, 5), ("f", 4, 2), ("r", 5, 2), ("f", 6, 200)], [[0], [4, 1], [2, 3], [5], [6]]),
            (24, true, 8, [("f", 0, 5), ("f", 1, 5), ("f", 0, 200), ("r", 0, 3), ("f", 4, 2), ("f", 0, 12), ("f", 6, 200), ("f", 7, 17), ("f", 8, 8), ("f", 9, 1), ("r", 10, 2)],
             [[4, 0, 1], [2], [7], [3], [5], [6], [8], [9], [10]]),
            (12, false, 8, [("r", 0, 17), ("f", 1, 17), ("f", 2, 3), ("f", 3, 3), ("f", 4, 12), ("f", 5, 5)], [[0], [2, 3, 5, 4, 1]]),
            (12, false, 4, [("f", 0, 4), ("f", 1, 5), ("f", 2, 5), ("f", 3, 12), ("f", 4, 12)], [[0, 1, 2], [3, 4]]),
            (24, true, 16, [("f", 0, 5), ("f", 1, 12), ("f", 2, 17), ("f", 3, 17), ("r", 4, 200), ("f", 5, 4), ("f", 6, 8), ("r", 7, 200)], [[5, 0], [1], [2], [3], [4], [6], [7]]),
        ]
        for c in cases {
            var batcher = Batcher(layers: c.layers, last: c.last, slots: c.slots), groups: [[Int]] = []
            var waiting = try c.frames.enumerated().map { i, f in  // as they arrive: numbers and booleans come out of JSON
                try Frame(Frame(["op": f.0 == "f" ? "forward" : "reset", "seq": f.1, "n": f.2, "batch": true, "id": i]).packed())
            }
            while !waiting.isEmpty { groups.append(batcher.take(&waiting).map { $0["id"]! }) }
            #expect(groups == c.groups)
        }
    }

    /// Both ends of the model open on this machine and compute, the last one with its draft head: without a GPU, as in the
    /// simulator, opening it once crashed the app. Needs the model file:
    /// TEST_RUNNER_BLIN_GGUF=/path/to/Qwen3.5-0.8B-Q8_0.gguf xcodebuild test -project ios/BLIN.xcodeproj -scheme BLIN -destination ...
    @Test(.enabled(if: gguf != nil), arguments: [(0, 2), (22, 24)])
    func bothEndsOfTheModelCompute(_ l0: Int, _ l1: Int) async throws {
        let shard = try await Shard.open(URL(filePath: Self.gguf!), l0, l1, context: 8 * 1024, slots: 8)
        #expect((shard.info.first != 0, shard.info.last != 0, shard.info.drafts != 0) == (l0 == 0, l1 == 24, l1 == 24))
        #expect(try await shard.benchmark() > 0)
    }
    private static let gguf = ProcessInfo.processInfo.environment["BLIN_GGUF"]

    @Test func titleMarksAreHidden() {
        #expect(String(AttributedString.answer("Why:\n### 1. The **sun**\nC# stays").characters) == "Why:\n1. The sun\nC# stays")
    }
}
