import SwiftUI

/// Two pages: what BLIN is, then what joining means for this phone.
struct Welcome: View {
    let done: (Bool) -> Void
    @State private var page = 0
    @State private var split = false
    private let lane = Lane(pieces: [.init(uid: 3, l0: 0, l1: 9, ready: true), .init(uid: 4, l0: 9, l1: 14, ready: true), .init(uid: 2, l0: 14, l1: 24, ready: true)], layers: 24)
    @State private var sparks = Sparks()

    var body: some View {
        VStack(spacing: 0) {
            HStack { Text("BLIN").font(.sign(26)).kerning(2).foregroundStyle(Color.ivory); Spacer(); TestNotice() }.padding(.horizontal, 24).padding(.top, 12)
            if page == 0 { what.transition(.move(edge: .leading).combined(with: .opacity)) } else { how.transition(.move(edge: .trailing).combined(with: .opacity)) }
        }
        .background { Night() }
    }

    private var what: some View {
        VStack(alignment: .leading, spacing: 0) {
            Spacer(minLength: 0)
            Opening(lane: lane, sparks: sparks, spread: split ? 1 : 0).frame(maxWidth: .infinity).frame(height: 250)
            Spacer(minLength: 0)
            Text("One AI, spread\nover many devices").font(.sign(38, .largeTitle)).foregroundStyle(Color.ivory)
            Text("BLIN cuts an open AI model into layers. A Raspberry Pi runs a few, \(Miner.name == "Mac" ? "a phone" : "a laptop") a few more, your \(Miner.name) the rest. Together, they answer.")
                .font(.text(18)).foregroundStyle(Color.muted).padding(.top, 14).fixedSize(horizontal: false, vertical: true)
            Button("Continue") { withAnimation(.smooth(duration: 0.5)) { page = 1 } }.buttonStyle(MainButton()).padding(.top, 30)
        }
        .padding(24)
        .task {
            try? await Task.sleep(for: .seconds(1.1))
            withAnimation(.smooth(duration: 1.6)) { split = true }
            try? await Task.sleep(for: .seconds(1.3))
            while !Task.isCancelled {
                sparks.add([(20, 110), (20, 90), (20, 130)], strong: true)
                try? await Task.sleep(for: .seconds(0.75))
            }
        }
    }

    private var how: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 26) {
                    Text("Your \(Miner.name) can\nrun a part of it").font(.sign(38, .largeTitle)).foregroundStyle(Color.ivory).padding(.top, 26)
                    fact("arrow.down.circle", "It downloads only its part", "From 100 MB to 800 MB of an open model, over Wi-Fi.")
                    fact("bolt", "It works while BLIN is open", "It computes for other people's questions, and rests when it is hot or low on battery.")
                    fact("hand.raised", "Your data stays yours", "The network sees the model of your \(Miner.name), a public key made for this app, and the numbers it computes. Nothing else.")
                    fact("flask", "This is a test", "It runs on Bittensor's test network. You collect test points that have no value: no money, no wallet.")
                }
            }
            .scrollBounceBehavior(.basedOnSize)
            Button("Join the test network") { done(true) }.buttonStyle(MainButton()).padding(.top, 16)
            Button("Just look around") { done(false) }.font(.sign(17)).foregroundStyle(Color.muted).frame(maxWidth: .infinity, minHeight: 48)
        }
        .padding(.horizontal, 24).padding(.bottom, 8)
    }

    private func fact(_ symbol: String, _ title: String, _ text: String) -> some View {
        HStack(alignment: .top, spacing: 16) {
            Image(systemName: symbol).font(.system(size: 24)).foregroundStyle(Color.gold).frame(width: 32)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.sign(20, .title3)).foregroundStyle(Color.ivory)
                Text(text).font(.text(16)).foregroundStyle(Color.muted).fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// The stage with an animated split: SwiftUI moves `spread`, the canvas draws each step.
private struct Opening: View, @MainActor Animatable {
    let lane: Lane, sparks: Sparks
    var spread: Double
    var animatableData: Double { get { spread } set { spread = newValue } }
    var body: some View { StageView(lane: lane, sparks: sparks, spread: spread) }
}
