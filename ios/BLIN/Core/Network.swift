import Foundation

/// What the validator says of the network, every few seconds (`/api/live`). Only what the app shows.
struct NetworkState: Decodable, Sendable {
    struct Device: Decodable, Sendable, Identifiable {
        let name: String
        let device: String?
        let uid: Int?
        let hotkey, role: String
        let layers: [Int]?
        let memMib, unitMs, rttMs, busyShare, payShare, computeShare, weight: Double?
        let auditsOk, auditsFailed, probation, earned, pending: Int?
        let banned: Bool?
        var id: String { hotkey }
        var online: Bool { role != "offline" && role != "gone" }
    }
    struct Piece: Decodable, Sendable { let uid: Int?; let l0, l1: Int; let ready: Bool }
    struct Validator: Decodable, Sendable {
        let hotkey: String
        let slots, probation: Int
        let paused, demo: Bool
    }
    struct Stats: Decodable, Sendable { let requests, tokens, audits, caught: Int; let tokS: Double; let weightsBlock: Int? }
    struct Curve: Decodable, Sendable {
        struct Point: Decodable, Sendable, Identifiable { let n: Int; let s: Double; var id: Int { n } }
        let points: [Point]
        let tokens: Int
        let done: Bool
    }
    let netuid, nLayer: Int
    let network, modelName, quant: String
    let block: Int?
    let needMib: Double
    let validator: Validator
    let devices: [Device]
    let lines: [[Piece]]
    let stats: Stats
    let curve: Curve?
    let lastAudit: Audit?
    let requests: [Question]
}

struct Audit: Decodable, Sendable { let uid: Int?; let name: String?; let l0, l1: Int?; let status: String; let calls: Int? }

struct Question: Decodable, Sendable, Identifiable {
    let id: Int
    let kind, prompt: String
    var status, text: String
    var tokens: Int
    var chain: [Int?]?
    var running: Bool { status == "running" }
}

/// One token on its way through a line, with the time each device took.
struct Pulse: Decodable, Sendable {
    struct Hop: Decodable, Sendable { let uid: Int?; let ms, compute: Double }
    let req: Int
    let kind: String
    let chain: [Int?]?
    let detail: [Hop]
    let text: String?
    let n: Int
}

/// Where the validator is, and the HTTP calls the app makes to it.
struct Endpoint: Sendable, Equatable {
    let url: URL, hotkey: String

    /// Reads the address on chain, or asks the test network whose address was typed in the settings.
    static func find(custom: String) async throws -> Endpoint {
        struct Who: Decodable { let hotkey: String }
        func identity(_ url: URL) async throws -> String {
            let (data, reply) = try await URLSession.shared.data(for: URLRequest(url: url.appending(path: "api/identity"), timeoutInterval: 12))
            guard (reply as? HTTPURLResponse)?.statusCode == 200 else { throw Failure("The test network is offline.") }
            return try JSONDecoder().decode(Who.self, from: data).hotkey
        }
        if !custom.isEmpty {
            guard let url = URL(string: custom.contains("://") ? custom : "http://\(custom)"), url.host() != nil
            else { throw Failure("This address is not valid.") }
            return Endpoint(url: url, hotkey: try await identity(url))
        }
        let found = try await Chain().validator()
        guard try await identity(found.url) == found.hotkey else { throw Failure("This is not the validator of subnet \(Chain.netuid).") }
        return Endpoint(url: found.url, hotkey: found.hotkey)
    }

    static let decoder = { let d = JSONDecoder(); d.keyDecodingStrategy = .convertFromSnakeCase; return d }()

    /// What the validator says over a WebSocket, as (kind, data), until it hangs up. Each message is "kind\n{json}".
    private func listen(_ path: String, timeout: Double, query: [URLQueryItem] = [], first: Data? = nil) -> AsyncThrowingStream<(String, Data), Error> {
        let address = url.appending(path: path).appending(queryItems: query).absoluteString.replacing(/^http/, with: "ws")
        let socket = URLSession.shared.webSocketTask(with: URLRequest(url: URL(string: address)!, timeoutInterval: timeout))
        socket.maximumMessageSize = 4 << 20
        return AsyncThrowingStream { out in
            let task = Task {
                socket.resume()
                do {
                    if let first { try await socket.send(.string(String(decoding: first, as: UTF8.self))) }
                    while true {
                        guard case .string(let text) = try await socket.receive(), let cut = text.firstIndex(of: "\n") else { continue }
                        out.yield((String(text[..<cut]), Data(text[text.index(after: cut)...].utf8)))
                    }
                } catch { out.finish(throwing: socket.closeCode == .normalClosure ? nil : error) }
            }
            out.onTermination = { _ in task.cancel(); socket.cancel(with: .goingAway, reason: nil) }
        }
    }

    func live() -> AsyncThrowingStream<(String, Data), Error> { listen("api/live", timeout: 30, query: [.init(name: "every", value: "3")]) }

    func ask(_ prompt: String, tokens: Int) throws -> AsyncThrowingStream<(String, Data), Error> {
        listen("api/generate", timeout: 120, first: try JSONSerialization.data(withJSONObject: ["prompt": prompt, "max_tokens": tokens, "temperature": 0.7]))
    }

    /// Asks for this phone's place on the subnet. True once it has one.
    func join(_ me: Identity, name: String) async throws -> Bool {
        struct Reply: Decodable { let status: String?; let detail: String? }
        let body = try JSONEncoder().encode(["name": name])
        var request = URLRequest(url: url.appending(path: "api/join"), timeoutInterval: 20)
        request.httpMethod = "POST"
        request.httpBody = body
        request.allHTTPHeaderFields = try me.headers(method: "POST", path: "/api/join", body: body, to: hotkey)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let (data, reply) = try await URLSession.shared.data(for: request)
        let answer = try? JSONDecoder().decode(Reply.self, from: data)
        guard (reply as? HTTPURLResponse)?.statusCode == 200 else { throw Failure(answer?.detail ?? "The network refused this phone.") }
        return answer?.status == "ready"
    }

    func socket(_ me: Identity) throws -> URLSessionWebSocketTask {
        var request = URLRequest(url: URL(string: url.appending(path: "ws").absoluteString.replacing(/^http/, with: "ws"))!, timeoutInterval: 20)
        request.allHTTPHeaderFields = try me.headers(method: "GET", path: "/ws", to: hotkey)
        let task = URLSession.shared.webSocketTask(with: request)
        task.maximumMessageSize = 64 << 20
        return task
    }
}
