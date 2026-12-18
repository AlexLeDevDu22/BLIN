import SwiftUI

@main struct BLINApp: App {
    var body: some Scene {
        WindowGroup {
            Root().preferredColorScheme(.dark).tint(.gold).foregroundStyle(Color.words)
                #if os(macOS)
                .frame(minWidth: 980, minHeight: 680)
                #endif
        }
        #if os(macOS)
        .defaultSize(width: 1280, height: 820)
        .windowStyle(.hiddenTitleBar)
        #endif
    }
}

struct Root: View {
    @State private var miner: Miner?
    @State private var problem: String?
    @State private var notice = true  // the demo notice, at every launch
    var body: some View {
        ZStack {
            Night()
            if let miner { Home(miner: miner) } else if let problem { Text(problem).font(.text(17)).padding(32) }
        }
        .sheet(isPresented: $notice) { DemoNotice { notice = false }.interactiveDismissDisabled() }
        .onAppear { if miner == nil { do { miner = Miner(me: try Identity.load()) } catch { problem = error.localizedDescription } } }
    }
}

struct Home: View {
    enum Tab { case phone, network, ask }
    let miner: Miner
    @State private var feed = Feed()
    @State private var asker = Asker()
    @State private var tab = Tab.phone
    @State private var stopped = false  // by iOS, when the app left the screen
    @AppStorage("welcomed") private var welcomed = false
    @AppStorage("memory") private var memory = 1024
    @AppStorage("address") private var address = ""
    @Environment(\.scenePhase) private var scene

    var body: some View {
        Group {
            if welcomed {
                #if os(macOS)
                MacHome(miner: miner, feed: feed, asker: asker, address: address, start: start)
                #else
                TabView(selection: $tab) {
                    SwiftUI.Tab("My \(Miner.name)", systemImage: ["iPad": "ipad", "Mac": "laptopcomputer"][Miner.name] ?? "iphone", value: .phone) { PhoneScreen(miner: miner, feed: feed, start: start) }
                    SwiftUI.Tab("Network", systemImage: "square.stack.3d.forward.dottedline", value: .network) { NetworkScreen(feed: feed, me: miner.me.address) }
                    SwiftUI.Tab("Ask", systemImage: "text.bubble", value: .ask) { AskScreen(asker: asker, feed: feed, address: address) }
                }
                #endif
            } else {
                Welcome { join in
                    withAnimation(.smooth(duration: 0.6)) { welcomed = true }
                    if join { start() } else { tab = .network }
                }
            }
        }
        .task(id: "\(address) \(scene == .active || Platform.isMac) \(welcomed)") { if welcomed, scene == .active || Platform.isMac { await feed.follow(custom: address, miner: miner) } }
        .onChange(of: scene) { _, now in  // iOS lets no app use the graphics chip in the background: leave properly, come back by itself
            guard !Platform.isMac else { return }  // a Mac keeps computing behind other windows
            if now == .background, miner.on { miner.stop(); stopped = true }
            if now == .active, stopped { stopped = false; start() }
        }
        .onChange(of: address) { if miner.on { miner.stop(); start() } }
        .onChange(of: memory) { if miner.on { miner.stop(); start() } }
    }
    private func start() { miner.start(custom: address, memory: memory) }
}

#if os(macOS)
/// The Mac's window: its own work on the left, always in sight; the network or the questions on the right.
struct MacHome: View {
    let miner: Miner, feed: Feed, asker: Asker, address: String
    let start: () -> Void
    @State private var pane = Pane.network
    enum Pane: String, CaseIterable { case network = "The network", ask = "Ask" }

    var body: some View {
        HStack(spacing: 0) {
            PhoneScreen(miner: miner, feed: feed, start: start).frame(width: 430)
            Rectangle().fill(Color.rule.opacity(0.8)).frame(width: 1).ignoresSafeArea()
            VStack(spacing: 0) {
                Picker("Show", selection: $pane) { ForEach(Pane.allCases, id: \.self) { Text($0.rawValue).tag($0) } }
                    .pickerStyle(.segmented).labelsHidden().frame(width: 280).padding(.top, 18).padding(.bottom, 6)
                Group {
                    if pane == .network { NetworkScreen(feed: feed, me: miner.me.address) } else { AskScreen(asker: asker, feed: feed, address: address) }
                }
                .frame(maxWidth: 920)
            }
            .frame(maxWidth: .infinity)
            .background { Night() }
        }
        .background { Night() }
    }
}
#endif
