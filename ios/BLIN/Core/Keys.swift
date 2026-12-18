import CryptoKit
import Foundation
import Security

/// This device's identity on the network: an ed25519 key made here, which never leaves the Keychain.
struct Identity: Sendable {
    let key: Curve25519.Signing.PrivateKey, address: String
    init(key: Curve25519.Signing.PrivateKey) { (self.key, address) = (key, SS58.encode(key.publicKey.rawRepresentation)) }

    static func load() throws -> Identity {
        var query: [CFString: Any] = [kSecClass: kSecClassGenericPassword, kSecAttrService: "blin.hotkey"]
        #if os(macOS)
        query[kSecUseDataProtectionKeychain] = true  // the same Keychain as on the iPhone, not the Mac's older one
        #endif
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query.merging([kSecReturnData: true]) { $1 } as CFDictionary, &item)
        if status == errSecSuccess, let data = item as? Data {
            return Identity(key: try .init(rawRepresentation: data))
        }
        guard status == errSecItemNotFound else { throw Failure("The Keychain refused to open (\(status)).") }
        let key = Curve25519.Signing.PrivateKey()
        let added = SecItemAdd(query.merging([kSecValueData: key.rawRepresentation,
                                              kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly]) { $1 } as CFDictionary, nil)
        guard added == errSecSuccess else { throw Failure("The Keychain refused to keep the key (\(added)).") }
        return Identity(key: key)
    }

    /// Headers that prove a request comes from this phone, for this validator, now (Bittensor's `btauth/1`).
    func headers(method: String, path: String, body: Data = Data(), to receiver: String,
                 nonce: UInt64 = UInt64(Date.now.timeIntervalSince1970 * 1e9)) throws -> [String: String] {
        let payload = Self.payload(method: method, path: path, body: body, nonce: nonce, from: address, to: receiver)
        return ["X-Bittensor-Version": "1", "X-Bittensor-Hotkey": address, "X-Bittensor-Receiver": receiver,
                "X-Bittensor-Nonce": String(nonce), "X-Bittensor-Crypto": "ed25519",
                "X-Bittensor-Signature": "0x" + (try key.signature(for: payload)).hex]
    }

    static func payload(method: String, path: String, body: Data, nonce: UInt64, from: String, to: String) -> Data {
        Data(["btauth/1", "ed25519", method, path, Data(SHA256.hash(data: body)).hex, String(nonce), from, to]
            .joined(separator: "\n").utf8)
    }
}

struct Failure: LocalizedError, Equatable {
    let errorDescription: String?
    init(_ text: String) { errorDescription = text }
}

extension Data {
    var hex: String { map { String(format: "%02x", $0) }.joined() }
    init?(hex: String) {
        let s = Array(hex.utf8.dropFirst(hex.hasPrefix("0x") ? 2 : 0))
        guard s.count % 2 == 0 else { return nil }
        self.init(capacity: s.count / 2)
        for i in stride(from: 0, to: s.count, by: 2) {
            guard let b = UInt8(String(decoding: s[i..<i + 2], as: UTF8.self), radix: 16) else { return nil }
            append(b)
        }
    }
}

/// Substrate addresses: base58 of 42, the public key and two bytes of checksum.
enum SS58 {
    private static let alphabet = Array("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")

    static func encode(_ key: Data) -> String {
        let body = [42] + [UInt8](key)
        var digits = [0]  // base 58, least significant first
        for byte in body + Blake2b.hash(Array("SS58PRE".utf8) + body)[0..<2] {
            var carry = Int(byte)
            for i in digits.indices {
                carry += digits[i] << 8
                digits[i] = carry % 58
                carry /= 58
            }
            while carry > 0 { digits.append(carry % 58); carry /= 58 }
        }
        return String(digits.reversed().map { alphabet[$0] })
    }

    static func decode(_ address: String) -> Data? {
        var bytes = [0]
        for c in address {
            guard var carry = alphabet.firstIndex(of: c) else { return nil }
            for i in bytes.indices {
                carry += bytes[i] * 58
                bytes[i] = carry & 255
                carry >>= 8
            }
            while carry > 0 { bytes.append(carry & 255); carry >>= 8 }
        }
        guard bytes.count == 35 else { return nil }
        let key = Data(bytes.reversed()[1..<33].map(UInt8.init))
        return encode(key) == address ? key : nil
    }
}

/// BLAKE2b-512 (RFC 7693) of a short message, for the checksum of addresses: CryptoKit does not have it.
enum Blake2b {
    private static let iv: [UInt64] = [0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1,
                                       0x510e527fade682d1, 0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179]
    private static let sigma: [[Int]] = [
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], [14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3],
        [11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4], [7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8],
        [9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13], [2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9],
        [12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11], [13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10],
        [6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5], [10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0]]

    static func hash(_ message: [UInt8]) -> [UInt8] {
        precondition(message.count <= 128)  // one block is all an address needs
        let block = message + [UInt8](repeating: 0, count: 128 - message.count)
        let m = (0..<16).map { i in (0..<8).reduce(UInt64(0)) { $0 | UInt64(block[i * 8 + $1]) << UInt64(8 * $1) } }
        var h = iv
        h[0] ^= 0x01010040
        var v = h + iv
        v[12] ^= UInt64(message.count)
        v[14] = ~v[14]
        func g(_ a: Int, _ b: Int, _ c: Int, _ d: Int, _ x: UInt64, _ y: UInt64) {
            func rot(_ x: UInt64, _ n: UInt64) -> UInt64 { x >> n | x << (64 - n) }
            v[a] = v[a] &+ v[b] &+ x; v[d] = rot(v[d] ^ v[a], 32)
            v[c] = v[c] &+ v[d]; v[b] = rot(v[b] ^ v[c], 24)
            v[a] = v[a] &+ v[b] &+ y; v[d] = rot(v[d] ^ v[a], 16)
            v[c] = v[c] &+ v[d]; v[b] = rot(v[b] ^ v[c], 63)
        }
        for round in 0..<12 {
            let s = sigma[round % 10]
            for i in 0..<4 { g(i, 4 + i, 8 + i, 12 + i, m[s[2 * i]], m[s[2 * i + 1]]) }
            for i in 0..<4 { g(i, 4 + (i + 1) % 4, 8 + (i + 2) % 4, 12 + (i + 3) % 4, m[s[8 + 2 * i]], m[s[9 + 2 * i]]) }
        }
        return (0..<8).flatMap { i in (0..<8).map { UInt8(truncatingIfNeeded: (h[i] ^ v[i] ^ v[i + 8]) >> UInt64(8 * $0)) } }
    }
}
