import SwiftUI

@main struct BLINApp: App {
    var body: some Scene { WindowGroup { Root().preferredColorScheme(.dark).tint(.gold).foregroundStyle(Color.words) } }
}

struct Root: View {
    @State private var miner: Miner?
    @State private var problem: String?
    var body: some View {
        ZStack {
            Night()
            if let miner { Home(miner: miner) } else if let problem { Text(problem).font(.text(17)).padding(32) }
        }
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
                TabView(selection: $tab) {
                    SwiftUI.Tab("My \(Miner.name)", systemImage: Miner.name == "iPad" ? "ipad" : "iphone", value: .phone) { PhoneScreen(miner: miner, feed: feed, start: start) }
                    SwiftUI.Tab("Network", systemImage: "square.stack.3d.forward.dottedline", value: .network) { NetworkScreen(feed: feed, me: miner.me.address) }
                    SwiftUI.Tab("Ask", systemImage: "text.bubble", value: .ask) { AskScreen(asker: asker, feed: feed, address: address) }
                }
            } else {
                Welcome { join in
                    withAnimation(.smooth(duration: 0.6)) { welcomed = true }
                    if join { start() } else { tab = .network }
                }
            }
        }
        .task(id: "\(address) \(scene == .active) \(welcomed)") { if welcomed, scene == .active { await feed.follow(custom: address, miner: miner) } }
        .onChange(of: scene) { _, now in  // iOS lets no app use the graphics chip in the background: leave properly, come back by itself
            if now == .background, miner.on { miner.stop(); stopped = true }
            if now == .active, stopped { stopped = false; start() }
        }
        .onChange(of: address) { if miner.on { miner.stop(); start() } }
        .onChange(of: memory) { if miner.on { miner.stop(); start() } }
    }
    private func start() { miner.start(custom: address, memory: memory) }
}
