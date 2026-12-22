import SwiftUI

/// A question to the network, its answer as it is written, and the devices that wrote it.
struct AskScreen: View {
    let asker: Asker, feed: Feed, address: String
    @State private var text = ""
    @FocusState private var typing: Bool
    private let ideas = ["Explain how a rainbow forms", "Write a haiku about the sea", "Why do cats purr?"]

    var body: some View {
        ScrollViewReader { page in
            ScrollView {
                VStack(alignment: .leading, spacing: 34) {
                    Text("Ask the network").font(.sign(34, .largeTitle)).foregroundStyle(Color.ivory).padding(.top, 8)
                    if asker.exchanges.isEmpty { empty }
                    ForEach(asker.exchanges) { Answer(exchange: $0, feed: feed).id($0.id) }
                }
                .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 24).padding(.bottom, 20)
            }
            .scrollDismissesKeyboard(.interactively)
            .onChange(of: asker.exchanges.last?.answer.count) { if let id = asker.exchanges.last?.id { page.scrollTo(id, anchor: .bottom) } }
        }
        .safeAreaInset(edge: .bottom) { field }
        .background { Night() }
    }

    private var empty: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Several devices will write the answer together, one word at a time. The model of this test is small: it can be wrong.").font(.text(17)).foregroundStyle(Color.muted)
            ForEach(ideas, id: \.self) { idea in
                Button { send(idea) } label: { Text(idea).font(.sign(19)).foregroundStyle(Color.ivory).frame(maxWidth: .infinity, minHeight: 50, alignment: .leading).overlay(alignment: .bottom) { Rectangle().fill(Color.rule).frame(height: 1) }.contentShape(.rect) }.buttonStyle(.plain)
            }
        }
    }

    private var field: some View {
        VStack(spacing: 8) {
            HStack(alignment: .bottom, spacing: 10) {
                TextField("Your question", text: $text, prompt: Text("Your question").foregroundStyle(Color.muted), axis: .vertical).lineLimit(1...5).font(.text(17)).focused($typing).submitLabel(.send)
                    .onSubmit { send(text) }.padding(.horizontal, 18).padding(.vertical, 13).background(.black.opacity(0.35), in: .rect(cornerRadius: 24)).overlay { RoundedRectangle(cornerRadius: 24).strokeBorder(typing ? Color.gold : .rule) }
                Button(asker.busy ? "Stop" : "Send", systemImage: asker.busy ? "stop.fill" : "arrow.up") { asker.busy ? asker.stop() : send(text) }
                    .labelStyle(.iconOnly).font(.system(size: 18, weight: .bold)).foregroundStyle(Color.ink).frame(width: 48, height: 48).background(Color.ivory, in: .circle)
                    .opacity(asker.busy || !trimmed.isEmpty ? 1 : 0.4).disabled(!asker.busy && trimmed.isEmpty)
            }
            Text("Public test: the devices can read your question.").font(.text(13, .caption)).foregroundStyle(Color.muted)
        }
        .padding(.horizontal, 20).padding(.vertical, 10)
        .background { LinearGradient(colors: [.clear, .ink, .ink], startPoint: .top, endPoint: .bottom).ignoresSafeArea() }
    }
    private var trimmed: String { text.trimmingCharacters(in: .whitespacesAndNewlines) }
    private func send(_ prompt: String) {
        let p = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !p.isEmpty, !asker.busy else { return }
        (text, typing) = ("", false)
        asker.ask(String(p.prefix(2000)), custom: address)
    }
}

private struct Answer: View {
    let exchange: Asker.Exchange, feed: Feed
    private var line: Feed.Line? { exchange.done ? nil : feed.lines.first { $0.lane.uids == exchange.by } }
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(exchange.prompt).font(.sign(23, .title2)).foregroundStyle(Color.ivory)
            if let line { StageView(lane: line.lane, sparks: line.sparks).frame(height: 130).padding(.horizontal, -12).transition(.opacity) }
            if !exchange.answer.isEmpty { Text(AttributedString.answer(exchange.answer)).font(.text(18)).foregroundStyle(Color.words).lineSpacing(3).textSelection(.enabled) }
            else if !exchange.done { Text("The question is on its way").font(.text(17)).foregroundStyle(Color.muted) }
            if let error = exchange.error { Text(error).font(.text(16)).foregroundStyle(Color.fail) }
            if !exchange.by.isEmpty, !exchange.answer.isEmpty {
                HStack(spacing: 6) {
                    ForEach(exchange.by, id: \.self) { DeviceIcon(name: feed.device($0)?.name ?? "", uid: $0) }
                    Text("\(exchange.done ? "Written" : "Being written") by \(exchange.by.map { feed.device($0)?.name ?? "a device" }.formatted(.list(type: .and)))").font(.text(14, .footnote)).foregroundStyle(Color.muted)
                }
                .accessibilityElement(children: .combine)
            }
            if exchange.moved { Text("A device left on the way: the others went on without losing a word.").font(.text(14, .footnote)).foregroundStyle(Color.gold) }
        }
        .animation(.smooth, value: exchange.done)
    }
}
