import Foundation
import Observation

/// The network, live: its state, the questions it answers and the tokens on their way.
@MainActor @Observable final class Feed {
    /// What a line shows: one of the questions it works on.
    @MainActor @Observable final class Line: Identifiable {
        let id: String
        fileprivate(set) var lane: Lane
        fileprivate(set) var question: Question?
        fileprivate(set) var atOnce = 0
        @ObservationIgnored let sparks = Sparks()
        @ObservationIgnored fileprivate var hold = Date.distantPast
        fileprivate init(id: String, lane: Lane) { (self.id, self.lane) = (id, lane) }
    }
    private(set) var state: NetworkState?
    private(set) var lines: [Line] = []
    private(set) var trouble: String?
    private(set) var checks: [Int: Bool] = [:]  // uid -> its last check, for a moment
    @ObservationIgnored private var questions: [Int: Question] = [:]

    func device(_ uid: Int?) -> NetworkState.Device? { state?.devices.first { $0.uid == uid && $0.online } ?? state?.devices.first { $0.uid == uid } }

    /// Follows the network until the task is cancelled.
    func follow(custom: String, miner: Miner) async {
        while !Task.isCancelled {
            do {
                let endpoint = try await Endpoint.find(custom: custom)
                for try await (kind, data) in endpoint.live() { read(kind, data, miner) }
                throw Failure("The test network is offline.")
            } catch {
                if Task.isCancelled { return }
                (trouble, state, lines) = ((error as? Failure)?.errorDescription ?? "The test network cannot be reached.", nil, [])
                try? await Task.sleep(for: .seconds(6))
            }
        }
    }

    private func read(_ kind: String, _ data: Data, _ miner: Miner) {
        let json = Endpoint.decoder
        switch kind {
        case "state":
            guard let s = try? json.decode(NetworkState.self, from: data) else { return }
            (state, trouble) = (s, nil)
            miner.follow(s)
            for q in s.requests where questions[q.id] == nil || !q.running { questions[q.id] = q }
            if questions.count > 80 { for id in questions.keys.sorted().prefix(questions.count - 40) { questions[id] = nil } }
            lines = s.validator.paused ? [] : s.lines.map { line in
                let lane = Lane(pieces: line.map { .init(uid: $0.uid, l0: $0.l0, l1: $0.l1, ready: $0.ready) }, layers: s.nLayer)
                let id = line.map { "\($0.uid ?? -1)" }.joined(separator: "-")
                let l = lines.first { $0.id == id } ?? Line(id: id, lane: lane)
                if l.lane != lane { l.lane = lane }
                return l
            }
            lines.forEach(choose)
        case "request":
            guard let q = try? json.decode(Question.self, from: data) else { return }
            questions[q.id] = q
            if let l = line(q.chain) { if l.question?.id == q.id { l.question = q }; choose(l) }
        case "pulse":
            guard let p = try? json.decode(Pulse.self, from: data), let l = line(p.chain) else { return }
            if var q = questions[p.req], q.running {
                q.text += p.text ?? ""
                q.tokens += 1
                questions[p.req] = q
                if l.question?.id == p.req { l.question = q }
            }
            l.sparks.add(p.detail.map { ($0.ms - $0.compute, $0.compute) }, strong: l.question?.id == p.req, mine: p.kind == "user")
        case "audit":
            guard let a = try? json.decode(Audit.self, from: data), let uid = a.uid, a.status == "pass" || a.status == "fail" else { return }
            checks[uid] = a.status == "pass"
            Task { try? await Task.sleep(for: .seconds(4)); checks[uid] = nil }
        default: break
        }
    }

    private func line(_ chain: [Int?]?) -> Line? { chain.flatMap { c in lines.first { $0.lane.uids == c } } }

    /// A line shows a person's question first; else it keeps the one on screen until its end can be read.
    private func choose(_ l: Line) {
        let running = questions.values.filter { $0.running && $0.chain == l.lane.uids }
        if l.atOnce != running.count { l.atOnce = running.count }
        if let person = running.first(where: { $0.kind == "user" }), l.question?.kind != "user" || l.question?.running != true { l.question = person }
        else if l.question?.running == true, running.contains(where: { $0.id == l.question?.id }) { l.hold = .now + 2 }
        else if l.hold < .now, let next = running.min(by: { $0.tokens < $1.tokens }) { l.question = next }
    }
}

/// The questions asked from this phone.
@MainActor @Observable final class Asker {
    struct Exchange: Identifiable {
        let id = UUID()
        let prompt: String
        var answer = ""
        var by: [Int?] = []
        var error: String?
        var done = false, moved = false
    }
    private(set) var exchanges: [Exchange] = []
    private(set) var busy = false
    private var task: Task<Void, Never>?

    func ask(_ prompt: String, custom: String) {
        guard !busy else { return }
        busy = true
        exchanges.append(Exchange(prompt: prompt))
        let i = exchanges.count - 1
        task = Task {
            do {
                for try await (kind, data) in try await Endpoint.find(custom: custom).ask(prompt, tokens: 400) {
                    switch kind {
                    case "chain": exchanges[i].by = (try? Endpoint.decoder.decode(Chain.self, from: data).chain.map(\.uid)) ?? []
                    case "token": exchanges[i].answer += (try? Endpoint.decoder.decode(Word.self, from: data).text) ?? ""
                    case "failover", "moved": exchanges[i].moved = true
                    case "error": throw Failure((try? Endpoint.decoder.decode(Message.self, from: data).message) ?? "The network could not answer.")
                    default: break
                    }
                }
            } catch where !Task.isCancelled { exchanges[i].error = (error as? Failure)?.errorDescription ?? "The test network cannot be reached." }
            catch {}
            exchanges[i].done = true
            busy = false
        }
    }
    func stop() { task?.cancel() }

    private struct Chain: Decodable { struct Hop: Decodable { let uid: Int? }; let chain: [Hop] }
    private struct Word: Decodable { let text: String }
    private struct Message: Decodable { let message: String }
}
