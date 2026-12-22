import Charts
import SwiftUI

/// The whole network, live: each line of devices with the question it answers, how it takes load, who takes part.
struct NetworkScreen: View {
    let feed: Feed, me: String
    @State private var library = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                Text("The network, live").font(.sign(34, .largeTitle)).foregroundStyle(Color.ivory).padding(.top, 8)
                if let s = feed.state { live(s) } else { offline }
            }
            .padding(.horizontal, 24).padding(.bottom, 30)
        }
        .background { Night() }
        .sheet(isPresented: $library) { Library() }
    }

    private var offline: some View {
        VStack(alignment: .leading, spacing: 10) {
            StageView(lane: Lane(pieces: [.init(uid: nil, l0: 0, l1: 24, ready: false)], layers: 24)).frame(height: 190)
            Text(feed.trouble == nil ? "Finding the network" : "The network is asleep").font(.sign(27, .title)).foregroundStyle(Color.ivory)
            Text(feed.trouble.map { "\($0) This test runs on a few devices that are not always on. BLIN looks for it again by itself." } ?? "Reading its address on the Bittensor test chain.")
                .font(.text(17)).foregroundStyle(Color.muted)
        }
    }

    @ViewBuilder private func live(_ s: NetworkState) -> some View {
        let online = s.devices.filter(\.online)
        Text("\(online.count == 1 ? "One device runs" : "\(online.count) devices run") one AI model. Each holds a few of its \(s.nLayer) layers, and the validator's golden rings check every hand-off.")
            .font(.text(17)).foregroundStyle(Color.muted).padding(.top, 8).fixedSize(horizontal: false, vertical: true)
        Button { library = true } label: {
            HStack(spacing: 10) {
                Image(systemName: "square.stack.3d.forward.dottedline").foregroundStyle(Color.gold)
                Text(s.modelName).font(.sign(17)).foregroundStyle(Color.ivory)
                Text("one of many").font(.text(14, .footnote)).foregroundStyle(Color.muted)
                Image(systemName: "chevron.down").font(.system(size: 12, weight: .bold)).foregroundStyle(Color.muted)
            }
            .padding(.horizontal, 16).frame(minHeight: 44).overlay { Capsule().strokeBorder(Color.rule) }.contentShape(.capsule)
        }
        .buttonStyle(.plain).padding(.top, 16)
        if feed.lines.isEmpty {
            Text(s.validator.paused ? "The network is stopped for now." : "The devices are sharing out the layers.").font(.sign(20)).foregroundStyle(Color.ivory).padding(.vertical, 40)
        }
        ForEach(feed.lines) { LineView(line: $0, feed: feed, me: me).padding(.top, 30) }
        if let curve = s.curve, curve.points.count > 2 { Load(curve: curve).padding(.top, 40) }
        Text("Who takes part").font(.sign(25, .title2)).foregroundStyle(Color.ivory).padding(.top, 40).padding(.bottom, 8)
        ForEach(online.sorted { ($0.uid ?? 0) < ($1.uid ?? 0) }) { DeviceRow(device: $0, mine: $0.hotkey == me, check: feed.checks[$0.uid ?? -1], layers: s.nLayer) }
        Text("\(s.stats.audits - s.stats.caught) checks passed, \(s.stats.caught) cheaters caught. Subnet \(s.netuid), block \((s.block ?? 0).formatted()).")
            .font(.text(14, .footnote)).foregroundStyle(Color.muted).padding(.top, 16)
    }
}

private struct LineView: View {
    let line: Feed.Line, feed: Feed, me: String
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if line.question?.kind == "user" { Text("A person asks").font(.sign(14, .footnote)).foregroundStyle(Color.gold).padding(.bottom, 4) }
            Text(line.question?.prompt ?? "Ready for a question").font(.sign(21, .title3)).foregroundStyle(Color.ivory).lineLimit(2)
            StageView(lane: line.lane, sparks: line.sparks).frame(height: 168).padding(.horizontal, -12)
            HStack(alignment: .top, spacing: 0) {
                ForEach(line.lane.pieces, id: \.l0) { p in
                    VStack(spacing: 3) {
                        DeviceIcon(name: feed.device(p.uid)?.name ?? "", uid: p.uid)
                        Text(feed.device(p.uid)?.hotkey == me ? "You" : feed.device(p.uid)?.name ?? "device").font(.sign(14, .footnote)).foregroundStyle(Color.ivory).lineLimit(1).minimumScaleFactor(0.7)
                        Text((p.l1 - p.l0).layers).font(.text(12, .caption)).foregroundStyle(Color.muted)
                    }
                    .frame(maxWidth: .infinity).accessibilityElement(children: .combine)
                }
            }
            Text(tail).font(.text(17)).foregroundStyle(Color.words).lineLimit(3, reservesSpace: true).frame(maxWidth: .infinity, alignment: .topLeading).padding(.top, 14)
            Text(line.atOnce > 1 ? "and \(line.atOnce - 1) more question\(line.atOnce > 2 ? "s" : "") at the same time" : " ").font(.text(14, .footnote)).foregroundStyle(Color.muted).padding(.top, 4)
        }
    }
    private var tail: String {  // the end of the answer, the part being written, in plain words that fit three lines
        let words = (line.question?.text ?? "").split { $0.isWhitespace || "*#`".contains($0) }
        var kept = words[...], length = words.reduce(0) { $0 + $1.count + 1 }
        while length > 105, let first = kept.first { length -= first.count + 1; kept = kept.dropFirst() }
        return (kept.count < words.count ? "… " : "") + kept.joined(separator: " ")
    }
}

extension AttributedString {
    /// The little Markdown a model writes.
    static func answer(_ text: String) -> AttributedString {
        let text = text.replacing(/(?m)^#{1,4} +/, with: "")  // titles: the inline syntax leaves their marks in
        return (try? AttributedString(markdown: text, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))) ?? AttributedString(text)
    }
}

/// How long the network takes for N questions asked at once, next to one after the other.
private struct Load: View {
    let curve: NetworkState.Curve
    private var one: Double { curve.points[0].s }
    private var best: NetworkState.Curve.Point? { curve.points.last { $0.n > 1 && $0.s < one * 1.25 } }
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(best.map { "\($0.n) questions in\nthe time of one" } ?? "Many questions at once").font(.sign(25, .title2)).foregroundStyle(Color.ivory)
            Text("While one device works on your question, the others work on someone else's.").font(.text(16)).foregroundStyle(Color.muted)
            Chart(curve.points) { p in
                AreaMark(x: .value("Questions", p.n), yStart: .value("Together", p.s), yEnd: .value("One after the other", Double(p.n) * one)).foregroundStyle(Color.pass.opacity(0.14))
                LineMark(x: .value("Questions", p.n), y: .value("Seconds", Double(p.n) * one), series: .value("How", "One after the other"))
                    .foregroundStyle(Color.muted).lineStyle(StrokeStyle(lineWidth: 2, dash: [3, 6]))
                LineMark(x: .value("Questions", p.n), y: .value("Seconds", p.s), series: .value("How", "Together")).foregroundStyle(Color.pass).lineStyle(StrokeStyle(lineWidth: 3, lineJoin: .round))
                PointMark(x: .value("Questions", p.n), y: .value("Seconds", p.s)).foregroundStyle(Color.pass).symbolSize(40)
            }
            .chartXScale(domain: 1...(curve.points.last?.n ?? 2), range: .plotDimension(padding: 8))
            .chartYScale(domain: 0...(Double(curve.points.last?.n ?? 2) * one))
            .chartXAxis { AxisMarks(values: [1, 4, 8, 12, 16, 24]) { AxisValueLabel(anchor: .top).font(.text(13, .caption)).foregroundStyle(Color.muted) } }
            .chartYAxis { AxisMarks(values: .automatic(desiredCount: 3)) { v in
                AxisGridLine().foregroundStyle(Color.rule.opacity(0.6))
                AxisValueLabel { if let s = v.as(Double.self) { Text("\(Int(s)) s") } }.font(.text(13, .caption)).foregroundStyle(Color.muted)
            } }
            .chartXAxisLabel(alignment: .center) { Text("questions asked at the same moment").font(.text(13, .caption)).foregroundStyle(Color.muted) }
            .frame(height: 200).padding(.top, 12)
            HStack(spacing: 18) {
                key(Color.pass, "together, on BLIN")
                key(Color.muted, "one after the other")
            }
            .padding(.top, 4)
        }
    }
    private func key(_ c: Color, _ text: String) -> some View {
        HStack(spacing: 7) { Capsule().fill(c).frame(width: 16, height: 3); Text(text).font(.text(14, .footnote)).foregroundStyle(Color.muted) }
    }
}

private struct DeviceRow: View {
    let device: NetworkState.Device, mine: Bool, check: Bool?, layers: Int
    var body: some View {
        HStack(spacing: 12) {
            DeviceIcon(name: device.name, uid: device.uid).font(.system(size: 22))
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 8) {
                    Text(mine ? "\(device.name), you" : device.name).font(.sign(19, .title3)).foregroundStyle(Color.ivory)
                    if let check { Image(systemName: check ? "checkmark.seal.fill" : "xmark.seal.fill").foregroundStyle(check ? Color.pass : .fail).transition(.scale.combined(with: .opacity)) }
                }
                Text(work).font(.text(14, .footnote)).foregroundStyle(Color.muted)
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 2) {
                Text((device.payShare ?? 0).formatted(.percent.precision(.fractionLength(0)))).font(.sign(21, .title3)).foregroundStyle(Color.ivory).monospacedDigit()
                Text("of the rewards").font(.text(12, .caption)).foregroundStyle(Color.muted)
            }
        }
        .padding(.vertical, 11).overlay(alignment: .top) { Rectangle().fill(Color.rule.opacity(0.7)).frame(height: 1) }
        .animation(.snappy, value: check).accessibilityElement(children: .combine)
    }
    private var work: String {
        switch device.role {
        case "serve": device.layers.map { "runs \(($0[1] - $0[0]).layers)\($0[1] == layers ? " and the output" : "")" } ?? "at work"
        case "banned": "sent wrong results: set aside"
        case "probing", "new": "the validator measures its speed"
        default: "getting its layers"
        }
    }
}

/// Every open model is made of layers: which one runs in this test, and what the biggest would take.
struct Library: View {
    struct Model: Decodable, Identifiable {
        let name, by, status: String
        let layers: Int, billions: Double
        var id: String { name }
        var gigabytes: Double { billions * 1.07 }
        var devices: Int { max(Int((gigabytes / 2).rounded(.up)), 1) }
    }
    private static let models: [Model] = Bundle.main.url(forResource: "models", withExtension: "json").flatMap { try? Data(contentsOf: $0) }.flatMap { try? JSONDecoder().decode([Model].self, from: $0) } ?? []
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    Text("Every open model is made of layers").font(.sign(28, .title)).foregroundStyle(Color.ivory)
                    Text("This test runs a small one, to fit a few devices. The split is the same for the biggest: more layers, so more devices.").font(.text(17)).foregroundStyle(Color.muted).padding(.top, 8).padding(.bottom, 18)
                    ForEach(Self.models) { row($0) }
                    Text("Devices needed if each lends 2 GB of memory. Sizes at 8 bits per number.").font(.text(14, .footnote)).foregroundStyle(Color.muted).padding(.top, 16)
                }
                .padding(24)
            }
            .background(Color.sheet)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
        .presentationDragIndicator(.visible)
    }
    private func row(_ m: Model) -> some View {
        HStack(alignment: .center) {
            VStack(alignment: .leading, spacing: 5) {
                Text(m.name).font(.sign(19, .title3)).foregroundStyle(Color.ivory)
                Canvas { g, size in
                    for i in 0..<m.layers {
                        let x = Double(i) * size.width / 80, w = size.width / 80 * 0.68
                        g.fill(Path { $0.addLines([CGPoint(x: x, y: 4), CGPoint(x: x + w, y: 0), CGPoint(x: x + w, y: 13), CGPoint(x: x, y: 17)]) }, with: .color(m.status == "running" ? .gold : m.status == "ready" ? Color.device(7) : .muted.opacity(0.45)))
                    }
                }
                .frame(height: 17).accessibilityHidden(true)
                Text("\(m.by), \(m.layers) layers, \(m.gigabytes.formatted(.number.precision(.fractionLength(m.gigabytes < 10 ? 1 : 0)))) GB").font(.text(13, .caption)).foregroundStyle(Color.muted)
            }
            Spacer(minLength: 14)
            VStack(alignment: .trailing, spacing: 3) {
                Text("\(m.devices) device\(m.devices > 1 ? "s" : "")").font(.sign(19, .title3)).foregroundStyle(Color.ivory)
                Text(m.status == "running" ? "in this test" : m.status == "ready" ? "next to be tested" : "planned").font(.text(13, .caption, bold: m.status == "running")).foregroundStyle(m.status == "running" ? Color.gold : .muted)
            }
            .frame(width: 118, alignment: .trailing)
        }
        .padding(.vertical, 12).overlay(alignment: .top) { Rectangle().fill(Color.rule.opacity(0.7)).frame(height: 1) }
        .accessibilityElement(children: .combine)
    }
}
