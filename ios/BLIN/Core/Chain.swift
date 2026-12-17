import Foundation

/// Reads the Bittensor test chain: who owns the subnet, and the address its validator wrote there.
struct Chain {
    static let netuid: UInt16 = 733
    var rpc = URL(string: "https://test.finney.opentensor.ai")!

    /// The public https address of the subnet owner's validator, and its hotkey.
    func validator() async throws -> (url: URL, hotkey: String) {
        let id = withUnsafeBytes(of: Self.netuid.littleEndian) { Data($0) }
        guard let owner = try await storage(Self.twox128("SubtensorModule") + Self.twox128("SubnetOwnerHotkey") + id),
              owner.count == 32 else { throw Failure("Subnet \(Self.netuid) is not on the test chain.") }
        let key = Self.twox128("Commitments") + Self.twox128("CommitmentOf") + id + Self.twox64(owner) + owner
        guard let value = try await storage(key), let text = Self.commitment(value), text.hasPrefix("blin:https://"),
              let url = URL(string: String(text.dropFirst(5)))
        else { throw Failure("The validator has not published its address yet.") }
        return (url, SS58.encode(owner))
    }

    private func storage(_ key: Data) async throws -> Data? {
        var request = URLRequest(url: rpc, timeoutInterval: 15)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: ["id": 1, "jsonrpc": "2.0", "method": "state_getStorage",
                                                                       "params": ["0x" + key.hex]])
        struct Reply: Decodable { let result: String? }
        let (data, _) = try await URLSession.shared.data(for: request)
        return try JSONDecoder().decode(Reply.self, from: data).result.flatMap { Data(hex: $0) }
    }

    /// The text of an on-chain commitment: deposit (u64), block (u32), one field, its length plus one, the text.
    static func commitment(_ value: Data) -> String? {
        let v = [UInt8](value)
        guard v.count > 14, v[12] == 4, (2...129).contains(v[13]), v.count >= 13 + Int(v[13]) else { return nil }
        return String(bytes: v[14..<13 + Int(v[13])], encoding: .utf8)
    }

    static func twox128(_ name: String) -> Data { xx64(Array(name.utf8), 0) + xx64(Array(name.utf8), 1) }
    static func twox64(_ data: Data) -> Data { xx64([UInt8](data), 0) }

    /// xxHash64, which Substrate uses to place values in its storage.
    private static func xx64(_ b: [UInt8], _ seed: UInt64) -> Data {
        let p: [UInt64] = [11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579, 2870177450012600261]
        func rot(_ x: UInt64, _ n: UInt64) -> UInt64 { x << n | x >> (64 - n) }
        func word(_ i: Int, _ n: Int) -> UInt64 { (0..<n).reduce(0) { $0 | UInt64(b[i + $1]) << UInt64(8 * $1) } }
        func mix(_ acc: UInt64, _ x: UInt64) -> UInt64 { rot(acc &+ x &* p[1], 31) &* p[0] }
        var i = 0, h = seed &+ p[4]
        if b.count >= 32 {
            var v = [seed &+ p[0] &+ p[1], seed &+ p[1], seed, seed &- p[0]]
            while i + 32 <= b.count {
                for k in 0..<4 { v[k] = mix(v[k], word(i, 8)); i += 8 }
            }
            h = rot(v[0], 1) &+ rot(v[1], 7) &+ rot(v[2], 12) &+ rot(v[3], 18)
            for x in v { h = (h ^ mix(0, x)) &* p[0] &+ p[3] }
        }
        h = h &+ UInt64(b.count)
        while i + 8 <= b.count { h = rot(h ^ mix(0, word(i, 8)), 27) &* p[0] &+ p[3]; i += 8 }
        if i + 4 <= b.count { h = rot(h ^ word(i, 4) &* p[0], 23) &* p[1] &+ p[2]; i += 4 }
        while i < b.count { h = rot(h ^ UInt64(b[i]) &* p[4], 11) &* p[0]; i += 1 }
        h = (h ^ h >> 33) &* p[1]
        h = (h ^ h >> 29) &* p[2]
        h ^= h >> 32
        return withUnsafeBytes(of: h.littleEndian) { Data($0) }
    }
}
