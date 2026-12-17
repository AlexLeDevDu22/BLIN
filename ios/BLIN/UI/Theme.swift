import SwiftUI

/// The look shared with the web dashboard: night blue, ivory for words, gold for the validator and nothing else.
extension Color {
    init(hex: UInt32) { self.init(red: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255) }
    static let ink = Color(hex: 0x0B1524), deep = Color(hex: 0x08101C), sheet = Color(hex: 0x101E32), rule = Color(hex: 0x24364F)
    static let ivory = Color(hex: 0xF4EBDA), words = Color(hex: 0xE8EEF5), muted = Color(hex: 0x9DAEC4)
    static let gold = Color(hex: 0xEDBE4F), pass = Color(hex: 0x5DD39E), fail = Color(hex: 0xFF6363)

    private static let devices: [UInt32] = [0x2FC4AE, 0xC9DA62, 0x4FC3F7, 0xFF9A5A, 0xA98BF5, 0x6CCB6A, 0xF07FB0, 0x5C82F5]
    /// A device keeps its colour everywhere, on the phone as on the dashboard.
    static func device(_ uid: Int?) -> Color {
        guard let uid, uid >= 0 else { return Color(hex: 0x8FA3BD) }  // no place on the subnet yet
        return Color(hex: devices[uid % devices.count])
    }
}

extension Font {
    static func sign(_ size: CGFloat, _ style: TextStyle = .body) -> Font { .custom("DINAlternate-Bold", size: size, relativeTo: style) }
    static func text(_ size: CGFloat, _ style: TextStyle = .body, bold: Bool = false) -> Font { .custom(bold ? "AvenirNext-DemiBold" : "AvenirNext-Regular", size: size, relativeTo: style) }
}

struct Night: View {
    var body: some View {
        RadialGradient(colors: [Color(hex: 0x142743), .ink, .deep], center: UnitPoint(x: 0.5, y: 0.28), startRadius: 0, endRadius: 620).ignoresSafeArea()
    }
}

struct MainButton: ButtonStyle {
    var quiet = false
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.sign(19)).foregroundStyle(quiet ? Color.ivory : .ink).frame(maxWidth: .infinity, minHeight: 54)
            .background(quiet ? AnyShapeStyle(.white.opacity(0.07)) : AnyShapeStyle(Color.ivory), in: .capsule)
            .overlay { if quiet { Capsule().strokeBorder(Color.rule) } }
            .scaleEffect(configuration.isPressed ? 0.97 : 1).animation(.spring(duration: 0.25), value: configuration.isPressed)
    }
}

/// Always in sight: this is a test, and nothing here is worth money.
struct TestNotice: View {
    var body: some View {
        Text("Test version. Points have no value.").font(.text(13, .footnote, bold: true)).foregroundStyle(Color.gold)
            .padding(.horizontal, 12).padding(.vertical, 6).overlay { Capsule().strokeBorder(Color.gold.opacity(0.45)) }
    }
}

struct DeviceIcon: View {
    let name: String, uid: Int?
    private var symbol: String {
        let s = name.lowercased()
        return if s.contains("ipad") || s.contains("tablet") { "ipad" } else if s.contains("phone") { "iphone" }
            else if s.contains("pi") || s.contains("board") { "cpu" } else if s.contains("macbook") || s.contains("laptop") { "macbook" } else { "desktopcomputer" }
    }
    var body: some View { Image(systemName: symbol).foregroundStyle(Color.device(uid)).frame(width: 28) }
}

extension Int { var layers: String { self == 1 ? "1 layer" : "\(self) layers" } }
