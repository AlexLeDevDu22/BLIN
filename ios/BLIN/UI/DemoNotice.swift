import SwiftUI

/// Shown at every launch: what this app is, and what it is not.
struct DemoNotice: View {
    let done: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack { Text("BLIN").font(.sign(26)).kerning(2).foregroundStyle(Color.ivory); Spacer(); TestNotice() }
            Text("This is a demo").font(.sign(36, .largeTitle)).foregroundStyle(Color.ivory).padding(.top, 28)
            Text("A way to try BLIN and to show how it works, before the real subnet.")
                .font(.text(17)).foregroundStyle(Color.muted).padding(.top, 8).fixedSize(horizontal: false, vertical: true)
            VStack(alignment: .leading, spacing: 22) {
                fact("flask", "On the test network", "Your \(Miner.name) joins BLIN's test subnet (\(Chain.netuid)) on Bittensor's test network, not the real one.")
                fact("text.bubble", "Questions made by the network", "The questions it answers are generated automatically, to test the network. You can ask your own in Ask.")
                fact("exclamationmark.triangle", "Not stable yet", "The test subnet can slow down, stop or restart at any time.")
                fact("gift", "Nothing to earn", "Mining here earns no reward. Test points have no value and cannot be exchanged.")
            }
            .padding(.top, 28)
            Spacer(minLength: 28)
            Button("I understand", action: done).buttonStyle(MainButton())
        }
        .padding(28)
        .frame(maxWidth: 560)
        .background { Night() }
    }

    private func fact(_ symbol: String, _ title: String, _ text: String) -> some View {
        HStack(alignment: .top, spacing: 16) {
            Image(systemName: symbol).font(.system(size: 22)).foregroundStyle(Color.gold).frame(width: 30)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.sign(19, .title3)).foregroundStyle(Color.ivory)
                Text(text).font(.text(16)).foregroundStyle(Color.muted).fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
    }
}
