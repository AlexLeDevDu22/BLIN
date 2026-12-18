import SwiftUI

/// This device's work: the layers it holds, lighting up with every token it computes, and what it earns.
struct PhoneScreen: View {
    let miner: Miner, feed: Feed
    let start: () -> Void
    @State private var sparks = Sparks()
    @State private var settings = false

    private var me: NetworkState.Device? { feed.state?.devices.first { $0.hotkey == miner.me.address } }
    /// The whole model around this device's layers, or around those it is about to get.
    private var lane: Lane {
        let n = feed.state?.nLayer ?? 24, uid = miner.uid
        if let line = feed.lines.first(where: { $0.lane.uids.contains(uid) && uid != nil })?.lane { return line }
        let l = miner.layers ?? 8..<16
        return Lane(pieces: ([(0, l.lowerBound, nil)] + [(l.lowerBound, l.upperBound, uid ?? -1)] + [(l.upperBound, n, nil)]).filter { $0.0 < $0.1 }
            .map { .init(uid: $0.2, l0: $0.0, l1: $0.1, ready: $0.2 != nil) }, layers: n)
    }
    private var filled: Double {
        if let d = miner.download { return Double(d.done) / Double(max(d.total, 1)) }
        return miner.layers == nil ? 0 : 1
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                HStack(alignment: .firstTextBaseline) {
                    Text("My \(Miner.name)").font(.sign(34, .largeTitle)).foregroundStyle(Color.ivory)
                    Spacer()
                    Button("Settings", systemImage: "gearshape") { settings = true }.labelStyle(.iconOnly).font(.system(size: 20)).foregroundStyle(Color.muted).frame(width: 44, height: 44).buttonStyle(.plain)
                }
                .padding(.top, Platform.isMac ? 30 : 0)  // below the window's buttons
                TestNotice().padding(.top, 2)
                StageView(lane: lane, sparks: sparks, style: .mine, mine: miner.uid ?? -1, filled: filled)
                    .frame(height: 330).padding(.horizontal, -24)
                status.padding(.top, 2)
                if miner.on { Button("Leave the network") { withAnimation { miner.stop() } }.buttonStyle(MainButton(quiet: true)).padding(.top, 22) }
                else { Button("Join the test network", action: start).buttonStyle(MainButton()).padding(.top, 22) }
                if miner.on || me != nil { figures.padding(.top, 30) }
            }
            .padding(.horizontal, 24).padding(.bottom, 30)
        }
        .background { Night() }
        .onChange(of: miner.frames) { sparks.add(lane.pieces.map { $0.uid == miner.uid ? (4, miner.speed ?? 20) : (2, 20) }, strong: true) }
        .sensoryFeedback(.success, trigger: miner.phase == .working) { _, now in now }
        .sheet(isPresented: $settings) { SettingsScreen(miner: miner) }
    }

    private var status: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title).font(.sign(27, .title)).foregroundStyle(Color.ivory).contentTransition(.opacity)
            Text(detail).font(.text(17)).foregroundStyle(Color.muted).fixedSize(horizontal: false, vertical: true).monospacedDigit()
        }
        .frame(maxWidth: .infinity, minHeight: 92, alignment: .topLeading)
        .animation(.smooth, value: title).accessibilityElement(children: .combine)
    }
    private var held: String {
        guard let l = miner.layers else { return "" }
        let end = l.upperBound == feed.state?.nLayer ? " and writes the words" : ""
        return l.count == 1 ? "layer \(l.upperBound)\(end)" : "layers \(l.lowerBound + 1) to \(l.upperBound)\(end)"
    }
    private var title: String {
        if miner.download != nil { return "Downloading its layers" }
        return switch miner.phase {
        case .off: "Ready to help"
        case .searching, .connecting: "Finding the network"
        case .registering: "Getting its place"
        case .measuring: "Measuring its speed"
        case .waiting: "Getting its layers"
        case .working: miner.busy.isEmpty ? "Ready for a question" : miner.busy.count == 1 ? "Working on a question" : "Working on \(miner.busy.count) questions"
        case .resting: "Resting"
        case .trouble: "Waiting for the network"
        }
    }
    private var detail: String {
        if let d = miner.download { return "\(d.done.formatted(.byteCount(style: .file))) of \(d.total.formatted(.byteCount(style: .file))). Only the layers it will run, not the whole model." }
        return switch miner.phase {
        case .off: "Lend a little computing power, and watch your \(Miner.name) become a part of an AI."
        case .searching, .connecting: "Reading its address on the Bittensor test chain."
        case .registering: "Its public key is being registered on subnet \(Chain.netuid). It takes about 15 seconds."
        case .measuring: "The validator times it on a few layers, to give it the right amount of work."
        case .waiting: "The network shares the model out again, with your \(Miner.name) in it."
        case .working: "It runs \(held) of \(feed.state?.modelName ?? miner.model?.title ?? "the model")."
        case .resting(let why): why
        case .trouble(let why): "\(why) It tries again by itself."
        }
    }

    private var figures: some View {
        VStack(spacing: 0) {
            row("Tokens computed", miner.frames.formatted(), "since it joined")
            row("Checks passed", (me?.auditsOk ?? 0).formatted(), me?.probation.map { $0 > 0 ? "\($0) to go before it earns points" : "the validator redoes its work to verify it" } ?? "")
            row("Test points", (me?.earned ?? 0).formatted(), "layers computed for each token, no value")
            row("Share of the rewards", (me?.payShare ?? 0).formatted(.percent.precision(.fractionLength(0))), me?.weight.map { "weight \($0.formatted(.number.precision(.fractionLength(0...3)))) on the test chain" } ?? "written on the test chain later")
            if let uid = miner.uid { row("Place on the subnet", "\(uid)", "its number (UID) on subnet \(feed.state?.netuid ?? Int(Chain.netuid))") }
        }
    }
    private func row(_ name: String, _ value: String, _ note: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 2) {
                Text(name).font(.text(17, bold: true)).foregroundStyle(Color.words)
                Text(note).font(.text(14, .footnote)).foregroundStyle(Color.muted)
            }
            Spacer(minLength: 12)
            Text(value).font(.sign(28, .title)).foregroundStyle(Color.ivory).monospacedDigit().contentTransition(.numericText()).animation(.snappy, value: value)
        }
        .padding(.vertical, 13).overlay(alignment: .top) { Rectangle().fill(Color.rule.opacity(0.7)).frame(height: 1) }
        .accessibilityElement(children: .combine)
    }
}
