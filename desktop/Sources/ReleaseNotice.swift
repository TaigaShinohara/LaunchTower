import Foundation
import UserNotifications
import AppKit

/// 通知には対象の識別子だけを渡す。指摘本文・応答・認証情報は載せない。
final class ReleaseNotice: NSObject, UNUserNotificationCenterDelegate, Sendable {
    static let shared = ReleaseNotice()

    @MainActor static func install() {
        #if !LAUNCHTOWER_UI_CHECK
        UNUserNotificationCenter.current().delegate = shared
        #endif
    }

    @MainActor static func allow() {
        #if !LAUNCHTOWER_UI_CHECK
        Task {
            _ = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])
            await ReleaseMonitor.shared.refreshPermission()
        }
        #endif
    }

    @MainActor static func post(title: String, body: String, release: String? = nil) {
        #if !LAUNCHTOWER_UI_CHECK
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.sound = .default
        let scope = ReleaseMonitor.shared.scope
        if let release { content.userInfo = ["scope": scope, "release": release] }
        let id = release.map { scope + "/" + $0 } ?? UUID().uuidString
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: id, content: content, trigger: nil))
        #endif
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping @Sendable () -> Void) {
        let info = response.notification.request.content.userInfo
        if response.actionIdentifier == UNNotificationDefaultActionIdentifier,
           let scope = info["scope"] as? String, let id = info["release"] as? String {
            Task { @MainActor in
                let monitor = ReleaseMonitor.shared
                guard monitor.scope == scope else { return }
                monitor.destination = id
                NSApp.activate(ignoringOtherApps: true)
                if !NSApp.windows.contains(where: { $0.isVisible && $0.canBecomeMain }) { monitor.reopen?() }
            }
        }
        completionHandler()
    }
}
