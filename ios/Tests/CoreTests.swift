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

    @Test func titleMarksAreHidden() {
        #expect(String(AttributedString.answer("Why:\n### 1. The **sun**\nC# stays").characters) == "Why:\n1. The sun\nC# stays")
    }
}
