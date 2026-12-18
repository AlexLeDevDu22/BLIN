import Foundation
#if os(iOS)
import UIKit
#else
import AppKit
#endif

/// What differs between the iPhone and the Mac, in one place.
@MainActor enum Platform {
    static var isMac: Bool {
        #if os(macOS)
        true
        #else
        ProcessInfo.processInfo.isiOSAppOnMac
        #endif
    }

    static var deviceName: String {
        #if os(macOS)
        "Mac"
        #else
        isMac ? "Mac" : UIDevice.current.userInterfaceIdiom == .pad ? "iPad" : "iPhone"
        #endif
    }

    private static var activity: NSObjectProtocol?
    /// iOS stops an app whose screen goes dark; a Mac that falls asleep stops computing too.
    static func keepAwake(_ on: Bool) {
        #if os(iOS)
        UIApplication.shared.isIdleTimerDisabled = on
        #else
        if on, activity == nil {
            activity = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "BLIN computes for the test network")
        } else if !on, let a = activity {
            ProcessInfo.processInfo.endActivity(a)
            activity = nil
        }
        #endif
    }

    /// Below 20% and unplugged, on an iPhone. iPhone apps on a Mac read a level of 0, so the rule skips them.
    static var lowBattery: Bool {
        #if os(iOS)
        let battery = UIDevice.current
        battery.isBatteryMonitoringEnabled = true
        return !isMac && battery.batteryState == .unplugged && (0..<0.2).contains(battery.batteryLevel)
        #else
        false
        #endif
    }

    static func copy(_ text: String) {
        #if os(iOS)
        UIPasteboard.general.string = text
        #else
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
        #endif
    }
}
