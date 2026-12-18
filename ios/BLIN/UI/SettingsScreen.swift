import SwiftUI

struct SettingsScreen: View {
    let miner: Miner
    @AppStorage("memory") private var memory = 1024
    @AppStorage("address") private var address = ""
    @AppStorage("mobileData") private var mobileData = false
    @State private var draft = ""
    @State private var stored = Weights.stored()
    @State private var copied = false
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Group {
                Section {
                    Picker("Memory it lends", selection: $memory) { ForEach(Miner.memoryChoices, id: \.self) { Text(Measurement(value: Double($0), unit: UnitInformationStorage.mebibytes).formatted(.byteCount(style: .memory))).tag($0) } }
                    #if os(iOS)
                    Toggle("Download over mobile data", isOn: $mobileData)
                    #endif
                    LabeledContent("Layers on this \(Miner.name)", value: stored.formatted(.byteCount(style: .file)))
                    Button("Delete the downloaded layers", role: .destructive) { miner.stop(); Weights.erase(); stored = Weights.stored() }.foregroundStyle(stored == 0 ? Color.muted : .fail).disabled(stored == 0)
                } header: { title("Its work") } footer: { note("More memory means more layers, more work and more test points. BLIN works only while it is open, and rests when your \(Miner.name) is hot, in Low Power Mode\(Platform.isMac ? "" : " or below 20% of battery").") }
                Section {
                    Button { Platform.copy(miner.me.address); copied = true } label: {
                        HStack(spacing: 14) {
                            Text(miner.me.address).font(.footnote.monospaced()).foregroundStyle(Color.words).frame(maxWidth: .infinity, alignment: .leading)
                            Image(systemName: copied ? "checkmark" : "doc.on.doc").foregroundStyle(Color.gold)
                        }
                    }
                    .accessibilityLabel("Copy its public address")
                } header: { title("Its public address") } footer: { note("A key made on this \(Miner.name) proves who it is to the network, and stays in its Keychain. BLIN is not a wallet: do not send anything to this address.") }
                Section {
                    TextField("Validator address", text: $draft, prompt: Text("Found on the Bittensor test chain")).labelsHidden()
                        #if os(iOS)
                        .textInputAutocapitalization(.never).keyboardType(.URL)
                        #endif
                        .autocorrectionDisabled().onSubmit { address = draft.trimmingCharacters(in: .whitespaces) }
                } header: { title("Another test network") } footer: { note("For developers: the address of a validator you run yourself, such as 192.168.1.20:8765. Leave it empty for subnet \(Chain.netuid).") }
                Section {
                    Text("The validator and the other devices see the kind of device this is, the memory it lends, its public address and the numbers it computes. A question you ask is read by the devices that answer it. BLIN has no account, no advertising and no tracker.")
                    Link("Source code, open to everyone", destination: URL(string: "https://github.com/AlexLeDevDu22/BLIN")!)
                } header: { title("What others see") } footer: { note("BLIN \(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""), a test version made for the Bittensor Global Hackathon 2026. Test points have no value and cannot be exchanged.") }
                }
                .listRowBackground(Color.ink.opacity(0.6)).listRowSeparatorTint(Color.rule)
            }
            .font(.text(17))
            .scrollContentBackground(.hidden).background(Color.sheet).navigationTitle("Settings").formStyle(.grouped)
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { address = draft.trimmingCharacters(in: .whitespaces); dismiss() } } }
        }
        .onAppear { draft = address }
        .presentationDragIndicator(.visible)
        #if os(macOS)
        .frame(width: 560, height: 640)
        #endif
    }
    private func title(_ t: String) -> some View { Text(t).font(.sign(19, .title3)).foregroundStyle(Color.ivory) }
    private func note(_ t: String) -> some View { Text(t).font(.text(14, .footnote)).foregroundStyle(Color.muted) }
}
