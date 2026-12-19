import Foundation

/// The open models this app can hold a part of, and where their weights come from.
struct ModelSource: Sendable {
    let id, title, repo, revision, file: String
    let layers: Int

    static let all = [ModelSource(id: "qwen3.5-0.8b", title: "Qwen3.5-0.8B", repo: "ggml-org/Qwen3.5-0.8B-GGUF",
                                  revision: "1c0b5292de5ccd62235595d1557c0d70d46c3d9d", file: "Qwen3.5-0.8B-{quant}.gguf", layers: 24)]

    func url(quant: String) -> URL {
        URL(string: "https://huggingface.co/\(repo)/resolve/\(revision)/\(file.replacing("{quant}", with: quant))")!
    }
}

/// The table of a GGUF file: where each tensor lies.
struct GGUF: Sendable {
    let data: UInt64
    let tensors: [(name: String, offset: UInt64)]  // in file order
    let size: UInt64

    struct Truncated: Error {}

    init(head: Data, size: UInt64) throws {
        var r = Reader(b: head)
        guard try r.int(4) == 0x46554747, try r.int(4) >= 2 else { throw Failure("The model file is not a GGUF file.") }
        let count = try r.int(8), entries = try r.int(8)
        var alignment: UInt64 = 32
        for _ in 0..<entries {
            let key = try r.string(), type = try r.int(4)
            if key == "general.alignment" { alignment = try r.int(4) } else { try r.skip(type) }
        }
        var found: [(String, UInt64)] = []
        for _ in 0..<count {
            let name = try r.string(), dims = try r.int(4)
            try r.move(8 * dims + 4)
            found.append((name, try r.int(8)))
        }
        let data = (UInt64(r.i) + alignment - 1) / alignment * alignment
        (self.data, self.size) = (data, size)
        tensors = found.map { ($0.0, $0.1 + data) }.sorted { $0.1 < $1.1 }
    }

    /// The parts of the file that layers [l0, l1) need: the table, the layers, and at either end of the model
    /// the vocabulary (the same table reads words in and writes them out). The block after the last layer drafts the next words.
    func ranges(_ l0: Int, _ l1: Int, layers: Int) -> [Range<UInt64>] {
        var out: [Range<UInt64>] = [0..<data]
        for (i, t) in tensors.enumerated() {
            let part = t.name.split(separator: ".")
            let wanted = part[0] == "blk" ? (l0..<(l1 == layers ? .max : l1)).contains(Int(part[1]) ?? -1) : l0 == 0 || l1 == layers
            guard wanted else { continue }
            let end = i + 1 < tensors.count ? tensors[i + 1].offset : size
            if out.last!.upperBound == t.offset { out[out.count - 1] = out.last!.lowerBound..<end } else { out.append(t.offset..<end) }
        }
        return out
    }

    private struct Reader {
        let b: Data
        var i = 0
        mutating func move(_ n: UInt64) throws {
            guard n <= UInt64(b.count - i) else { throw Truncated() }
            i += Int(n)
        }
        mutating func int(_ n: Int) throws -> UInt64 {
            let at = i
            try move(UInt64(n))
            return (0..<n).reduce(UInt64(0)) { $0 | UInt64(b[b.startIndex + at + $1]) << UInt64(8 * $1) }
        }
        mutating func string() throws -> String {
            let n = try int(8), at = i
            try move(n)
            return String(decoding: b[b.startIndex + at..<b.startIndex + i], as: UTF8.self)
        }
        mutating func skip(_ type: UInt64) throws {
            let sizes: [UInt64: UInt64] = [0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8]
            if let n = sizes[type] { return try move(n) }
            if type == 8 { return try move(try int(8)) }
            guard type == 9 else { throw Failure("The model file has an unknown field type (\(type)).") }
            let item = try int(4), count = try int(8)
            if let n = sizes[item] { return try move(n * count) }
            for _ in 0..<count { try skip(item) }
        }
    }
}

/// A model file of full size on disk, with only the blocks this phone needs filled in: the rest are holes, which
/// take no room. A download that stops goes on where it was.
actor Weights {
    static let block: UInt64 = 4 << 20
    let remote: URL, local: URL, index: URL
    private var done: Set<Int> = []
    private var size: UInt64 = 0
    private var table: GGUF?

    static let folder = URL.applicationSupportDirectory.appending(path: "models")

    init(_ model: ModelSource, quant: String) {
        remote = model.url(quant: quant)
        local = Self.folder.appending(path: remote.lastPathComponent)
        index = local.appendingPathExtension("blocks")
    }

    /// Bytes on this phone's disk.
    static func stored() -> Int64 {
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.totalFileAllocatedSizeKey])) ?? []
        return files.reduce(0) { $0 + Int64((try? $1.resourceValues(forKeys: [.totalFileAllocatedSizeKey]).totalFileAllocatedSize) ?? 0) }
    }
    static func erase() { try? FileManager.default.removeItem(at: folder) }

    /// Makes sure layers [l0, l1) are on disk, and returns the file. `progress` gets the bytes here and needed.
    func fetch(_ l0: Int, _ l1: Int, layers: Int, progress: @Sendable (Int64, Int64) -> Void) async throws -> URL {
        try await open()
        var head = 4
        while table == nil {  // its table comes first, as long as the vocabulary makes it
            try await download(Array(0..<head), progress: progress)
            let file = try FileHandle(forReadingFrom: local)
            defer { try? file.close() }
            do { table = try GGUF(head: file.read(upToCount: head * Int(Self.block)) ?? Data(), size: size) } catch is GGUF.Truncated { head *= 2 }
        }
        let blocks = Set(table!.ranges(l0, l1, layers: layers).flatMap { Int($0.lowerBound / Self.block)...Int(($0.upperBound - 1) / Self.block) })
        try await download(blocks.sorted(), progress: progress)
        return local
    }

    private func open() async throws {
        let files = FileManager.default
        if size > 0, !files.fileExists(atPath: local.path) { (size, done, table) = (0, [], nil) }  // erased in Settings: start again
        guard size == 0 else { return }
        if files.fileExists(atPath: local.path), let data = try? Data(contentsOf: index), let saved = try? JSONDecoder().decode(Set<Int>.self, from: data) {
            size = try files.attributesOfItem(atPath: local.path)[.size] as? UInt64 ?? 0
            done = saved
            if size > 0 { return }
        }
        var request = URLRequest(url: remote)
        request.setValue("bytes=0-0", forHTTPHeaderField: "Range")
        let (_, reply) = try await URLSession.shared.data(for: request)
        guard let http = reply as? HTTPURLResponse, http.statusCode == 206, let total = http.value(forHTTPHeaderField: "Content-Range")?.split(separator: "/").last.flatMap({ UInt64($0) })
        else { throw Failure("The model's host did not answer as expected.") }
        try files.createDirectory(at: Self.folder, withIntermediateDirectories: true)
        var folder = Self.folder, values = URLResourceValues()
        values.isExcludedFromBackup = true
        try folder.setResourceValues(values)
        files.createFile(atPath: local.path, contents: nil)
        let file = try FileHandle(forWritingTo: local)
        try file.truncate(atOffset: total)  // a hole of the whole size
        try file.close()
        (size, done) = (total, [])
    }

    private func download(_ blocks: [Int], progress: @Sendable (Int64, Int64) -> Void) async throws {
        let last = Int((size - 1) / Self.block), blocks = blocks.filter { $0 <= last }
        let missing = blocks.filter { !done.contains($0) }, total = Int64(blocks.count) * Int64(Self.block)
        var here = Int64(blocks.count - missing.count) * Int64(Self.block)
        progress(here, total)
        guard !missing.isEmpty else { return }
        let file = try FileHandle(forWritingTo: local), remote = remote, size = size
        defer { try? file.close() }
        try await withThrowingTaskGroup(of: (Int, Data).self) { group in
            var next = missing.makeIterator()
            func add() {
                guard let i = next.next() else { return }
                group.addTask { (i, try await Self.block(i, of: remote, size: size)) }
            }
            for _ in 0..<4 { add() }
            while let (i, data) = try await group.next() {
                try file.seek(toOffset: UInt64(i) * Self.block)
                try file.write(contentsOf: data)
                done.insert(i)
                try JSONEncoder().encode(done).write(to: index, options: .atomic)
                here += Int64(Self.block)
                progress(here, total)
                add()
            }
        }
    }

    private static func block(_ i: Int, of url: URL, size: UInt64) async throws -> Data {
        let from = UInt64(i) * block, to = min(from + block, size) - 1
        var request = URLRequest(url: url, timeoutInterval: 60)
        request.allowsExpensiveNetworkAccess = UserDefaults.standard.bool(forKey: "mobileData")
        request.setValue("bytes=\(from)-\(to)", forHTTPHeaderField: "Range")
        for attempt in 1... {
            do {
                let (data, reply) = try await URLSession.shared.data(for: request)
                if (reply as? HTTPURLResponse)?.statusCode == 206, data.count == Int(to - from + 1) { return data }
            } catch let e as URLError where e.networkUnavailableReason == .expensive {
                throw Failure("Connect to Wi-Fi to download its layers, or allow mobile data in the settings.")
            } catch let e as URLError where e.code != .cancelled && attempt < 4 {}
            try Task.checkCancellation()
            if attempt >= 4 { throw Failure("The download of the layers stopped. Check your connection.") }
            try await Task.sleep(for: .seconds(attempt))
        }
        fatalError("unreachable")
    }
}
