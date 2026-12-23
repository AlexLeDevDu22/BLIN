import Foundation
import Observation
import os

/// This phone at work on the subnet: it joins, downloads the layers it is given, computes them, and answers.
@MainActor @Observable final class Miner {
    enum Phase: Equatable {
        case off
        case searching, registering, connecting  // on its way in
        case measuring                           // the validator times it on a few layers
        case waiting                             // measured, no layers yet
        case working
        case resting(String)                     // stopped by itself: heat, battery
        case trouble(String)                     // tries again by itself
    }
    private(set) var phase = Phase.off
    private(set) var layers: Range<Int>?
    private(set) var download: (done: Int64, total: Int64)?
    private(set) var model: ModelSource?
    private(set) var uid: Int?
    private(set) var speed: Double?      // ms per token, for all its layers
    private(set) var frames = 0          // tokens computed since it started
    private(set) var beat = Date.distantPast  // the last one
    private(set) var busy: Set<Int> = [] // questions it is working on
    private(set) var endpoint: Endpoint?

    var on: Bool { phase != .off }
    let me: Identity
    private var loop: Task<Void, Never>?
    private var tries = 0                // connections lost in a row
    private var shard: Shard?
    private var assigned: (l0: Int, l1: Int, context: Int, slots: Int)?
    private var weights: Weights?
    private var batcher: Batcher?
    private var waiting: [Frame] = []    // what the validator asked for and is not done yet

    init(me: Identity) { self.me = me }

    static var name: String { Platform.deviceName }
    /// Memory the phone lends: what a model part may take, out of what iOS lets one app use.
    static let memoryChoices = [512, 1024, 1536, 2048]

    func start(custom: String, memory: Int) {
        guard loop == nil else { return }
        (frames, phase) = (0, .searching)
        Platform.keepAwake(true)
        loop = Task { await run(custom: custom, memory: memory) }
    }

    func stop() {
        loop?.cancel()
        loop = nil
        Platform.keepAwake(false)
        leave()
        phase = .off
    }

    private func leave() {
        (shard, batcher, assigned, layers, speed, download) = (nil, nil, nil, nil, nil, nil)
        busy = []
    }

    /// Why this phone should not work now, if any.
    private static var reason: String? {
        let info = ProcessInfo.processInfo
        if info.thermalState == .serious || info.thermalState == .critical { return "Your \(name) is hot. It rests and comes back by itself." }
        if info.isLowPowerModeEnabled { return "Low Power Mode is on." }
        if Platform.lowBattery { return "The battery is below 20%. Plug in your \(name)." }
        return nil
    }

    private func run(custom: String, memory: Int) async {
        tries = 0
        while !Task.isCancelled {
            do {
                if let why = Self.reason {
                    phase = .resting(why)
                    try await Task.sleep(for: .seconds(5))
                    continue
                }
                phase = .searching
                let endpoint = try await Endpoint.find(custom: custom)
                self.endpoint = endpoint
                while try await !endpoint.join(me, name: Self.name) {
                    phase = .registering
                    try await Task.sleep(for: .seconds(3))
                }
                phase = .connecting
                try await serve(endpoint, memory: memory)
            } catch {
                if Task.isCancelled { break }
                tries += 1
                leave()
                phase = .trouble((error as? Failure)?.errorDescription ?? "The test network cannot be reached.")
                try? await Task.sleep(for: .seconds(min(3 * tries, 30)))
            }
        }
    }

    private func serve(_ endpoint: Endpoint, memory: Int) async throws {
        let socket = try endpoint.socket(me)
        socket.resume()
        defer { socket.cancel(with: .goingAway, reason: nil); leave() }
        try await socket.send(.data(Frame(["op": "hello", "name": Self.name, "device": Self.hardware, "os": ProcessInfo.processInfo.isiOSAppOnMac ? "macOS" : "iOS", "arch": "arm64",
                                           "cpus": ProcessInfo.processInfo.activeProcessorCount,
                                           "ram_mib": Int(ProcessInfo.processInfo.physicalMemory >> 20), "mem_mib": memory,
                                           "gpu": "metal", "partial": true]).packed()))
        // Frames are read as they come: the connection stays alive during a long download, and what waits is computed together.
        waiting = []
        let (news, inbox) = AsyncThrowingStream<Void, Error>.makeStream(bufferingPolicy: .bufferingNewest(1))
        let reader = Task {
            do {
                while true {
                    guard case .data(let d) = try await socket.receive() else { continue }
                    let frame = try Frame(d)
                    if frame["op"] == "welcome" {
                        (uid, phase, tries) = (frame["uid"], .measuring, 0)
                        continue
                    }
                    if frame["op"] == "assign" { waiting = [] }  // nobody waits any more for what was asked of the old layers
                    waiting.append(frame)
                    inbox.yield()
                }
            } catch { inbox.finish(throwing: error) }
        }
        let guardian = Task {
            while Self.reason == nil { try await Task.sleep(for: .seconds(2)) }
            inbox.finish()
        }
        defer { reader.cancel(); guardian.cancel() }
        do {
            for try await _ in news {
                while !waiting.isEmpty {
                    let frames = batcher?.take(&waiting) ?? [waiting.removeFirst()], start = ContinuousClock.now
                    let answers = try await answer(frames), ms = (ContinuousClock.now - start) / .milliseconds(1)
                    for (frame, (reply, body)) in zip(frames, answers) {
                        let reply = reply.merging(["id": frame["id"] as Int? ?? 0, "ms": ms, "b": frames.count]) { $1 }
                        try await socket.send(.data(Frame(reply, body).packed()))
                    }
                }
            }
        } catch {
            if let reason = socket.closeReason.flatMap({ String(data: $0, encoding: .utf8) }), !reason.isEmpty { throw Failure("The validator closed the connection: \(reason).") }
            throw error
        }
    }

    /// What each frame asked for: several only if they are passes computed together.
    private func answer(_ frames: [Frame]) async throws -> [([String: any Sendable], Data)] {
        var replies = [([String: any Sendable], Data)](repeating: (["ok": true], Data()), count: frames.count)
        func refuse(_ i: Int, _ error: any Error) { replies[i].0 = ["ok": false, "error": error.localizedDescription] }
        do {
            if frames[0]["op"] == "forward" {
                for (i, y) in try await forward(frames).enumerated() { do { replies[i].1 = try y.get() } catch { refuse(i, error) } }
            } else if frames[0]["op"] == "speed" {  // of this connection
                replies[0].1 = Data(count: 1024 * min(max(frames[0]["kb"] ?? 0, 0), 4096))
            } else {
                try await handle(frames[0], &replies[0].0)
            }
        } catch {
            try Task.checkCancellation()
            for i in frames.indices { refuse(i, error) }
        }
        return replies
    }

    private func forward(_ frames: [Frame]) async throws -> [Result<Data, Failure>] {
        guard let shard else { throw Failure("no layers loaded") }
        let jobs = try frames.map { f in
            guard let seq: Int = f["seq"], let pos: Int = f["pos"], let n: Int = f["n"], let out = (f["out"] as String?)?.first,
                  let numbers = Numbers(rawValue: f["dtype"] ?? "float32") else { throw Failure("bad frame") }
            func number(_ key: String) -> Float { Float((f[key] as Double?) ?? 0) }
            return Shard.Job(sequence: seq, position: pos, count: n, out: out, numbers: numbers, check: f["check"] ?? 0, draft: f["draft"] ?? 0,
                             minP: number("min_p"), step: number("step"), temperature: number("temperature"), seed: f["seed"] ?? 0, payload: f.payload)
        }
        let y = try await shard.run(jobs)
        busy.formUnion(jobs.map(\.sequence))
        self.frames += jobs.count
        beat = .now
        return y
    }

    private func handle(_ f: Frame, _ reply: inout [String: any Sendable]) async throws {
        switch f["op"] as String? {
        case "reset":
            guard let seq: Int = f["seq"] else { throw Failure("bad frame") }
            busy.remove(seq)
            if f["keep"] != true { try await shard?.reset(seq) }  // kept: the conversation may go on with another question
        case "wake":
            break
        case "fetch", "assign":
            guard let l0: Int = f["l0"], let l1: Int = f["l1"] else {  // no layers for now
                if f["op"] == "assign" { leave(); phase = .waiting; reply["shard"] = NSNull() }
                break
            }
            guard let id: String = f["model"], let quant: String = f["quant"], let source = ModelSource.all.first(where: { $0.id == id }), quant.allSatisfy({ $0.isLetter || $0.isNumber || $0 == "_" }), 0 <= l0, l0 < l1, l1 <= source.layers
            else { throw Failure("This app cannot run this model.") }
            model = source
            if weights == nil || weights?.remote != source.url(quant: quant) { weights = Weights(source, quant: quant) }
            let file = try await weights!.fetch(l0, l1, layers: source.layers) { done, total in
                Task { @MainActor in self.download = done < total ? (done, total) : nil }
            }
            guard f["op"] == "assign" else { break }
            leave()  // the memory of the old layers first
            let context = f["n_ctx"] ?? 4096, slots = f["n_seq"] ?? 1
            let shard = try await Shard.open(file, l0, l1, context: context, slots: slots)
            let ms = try await shard.benchmark(), i = shard.info
            (self.shard, assigned, layers, speed) = (shard, (l0, l1, context, slots), l0..<l1, ms)
            batcher = Batcher(layers: l1 - l0, last: i.last != 0, slots: slots)
            func named(_ parts: [Part]) -> [[any Sendable]] { parts.map { [$0.name, $0.width] } }
            reply["shard"] = ["in": named(shard.takes), "out": named(shard.gives), "model": id, "quant": quant, "engine": "llama.cpp \(quant) metal", "l0": Int(i.l0), "l1": Int(i.l1),
                              "n_layer": Int(i.n_layer), "n_embd": Int(i.n_embd), "first": i.first != 0, "last": i.last != 0,
                              "max_draft": Int(i.max_draft), "drafts": i.drafts != 0, "int8": true, "n_seq": slots, "ms_per_token": (ms * 100).rounded() / 100] as [String: any Sendable]
        default:
            throw Failure("unknown op")
        }
    }

    /// The network's plan says when a measure becomes real work.
    func follow(_ state: NetworkState) {
        guard shard != nil || phase == .measuring || phase == .waiting || phase == .working else { return }
        switch state.devices.first(where: { $0.hotkey == me.address && $0.online })?.role {
        case "serve": phase = .working
        case "probing", "new": phase = .measuring
        case "standby", "loading": phase = .waiting
        case "banned": phase = .trouble("The validator found wrong results from this \(Self.name) and set it aside for a while.")
        default: break
        }
    }

    static let hardware: String = {
        var info = utsname()
        uname(&info)
        let code = withUnsafeBytes(of: &info.machine) { String(decoding: $0.prefix { $0 != 0 }, as: UTF8.self) }
        if Platform.isMac {  // uname says "iPad8,6" or "arm64" there: ask for the chip instead
            var size = 0
            sysctlbyname("machdep.cpu.brand_string", nil, &size, nil, 0)
            var chip = [CChar](repeating: 0, count: max(size, 1))
            sysctlbyname("machdep.cpu.brand_string", &chip, &size, nil, 0)
            let name = String(cString: chip)
            return name.isEmpty ? "Mac" : name
        }
        return ProcessInfo.processInfo.environment["SIMULATOR_MODEL_IDENTIFIER"].map { "\($0) (simulator)" } ?? code
    }()
}

/// One message of the protocol: the length of a JSON header, the header, then raw numbers.
struct Frame {
    var header: [String: any Sendable]
    var payload: Data

    init(_ header: [String: any Sendable], _ payload: Data = Data()) { (self.header, self.payload) = (header, payload) }

    init(_ data: Data) throws {
        guard data.count >= 4 else { throw Failure("bad frame") }
        let n = data.withUnsafeBytes { Int($0.loadUnaligned(as: UInt32.self).littleEndian) }
        guard n <= data.count - 4, let h = try JSONSerialization.jsonObject(with: data.dropFirst(4).prefix(n)) as? [String: any Sendable]
        else { throw Failure("bad frame") }
        (header, payload) = (h, data.dropFirst(4 + n))
    }

    subscript<T>(_ key: String) -> T? { header[key] as? T }

    func packed() throws -> Data {
        let h = try JSONSerialization.data(withJSONObject: header)
        return withUnsafeBytes(of: UInt32(h.count).littleEndian) { Data($0) } + h + payload
    }
}
