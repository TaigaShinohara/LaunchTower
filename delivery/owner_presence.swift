// Native boundary shared by the installed app and the source CLI. No passwords cross this process.
import CryptoKit
import Foundation
import LocalAuthentication
import Security

struct Request: Decodable, Sendable {
    let purpose: String
    let subject: String
    let scope: String
    let reference: String
    let stamp: String
    let automatic: Bool
    let verify: String?

    var reason: String? {
        let action: String
        switch purpose {
        case "submit": action = "今すぐ審査に提出"
        case "publish": action = "今すぐ公開"
        case "save-submit": action = "後で審査に提出する承認を保存"
        case "save-publish": action = "後で公開する承認を保存"
        case "standing": action = "今後の版の自動提出を許可（取り消すまで）"
        case "risk": action = "高の指摘を未対応のまま承認"
        case "screen-submit": action = "管理画面での審査提出を承認"
        case "screen-publish": action = "審査通過後の自動公開を承認"
        default: return nil
        }
        guard !subject.isEmpty, subject.count <= 1024, scope.count == 64,
              scope.allSatisfy({ $0.isHexDigit }), reference.count == 64,
              reference.allSatisfy({ $0.isHexDigit }), stamp.count <= 64,
              [subject, stamp].allSatisfy({ $0.utf8.allSatisfy { (33...126).contains($0) } }) else { return nil }
        let effect = automatic ? "（審査後に自動公開）" : ""
        return "\(action)\(effect)　\(subject)　確認票 \(reference.prefix(10))"
    }

    // Every displayed field is bound to the signature. A CLI confirmation value is only one input.
    var message: Data {
        Data("LaunchTower.owner.v1\n\(purpose)\n\(subject)\n\(scope)\n\(reference)\n\(stamp)\n\(automatic)".utf8)
    }
}

enum Failure: Error { case unavailable }
typealias DeviceKey = SecureEnclave.P256.Signing.PrivateKey

// The device-wrapped reference is outside the portable ledger. Never accept a caller's verification key.
func deviceKey(_ context: LAContext, create: Bool) throws -> DeviceKey {
    let manager = FileManager.default
    let directory = manager.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/LaunchTower Owner Authentication", isDirectory: true)
    let url = directory.appendingPathComponent("device-v1")
    if manager.fileExists(atPath: url.path) {
        let attributes = try manager.attributesOfItem(atPath: url.path)
        guard attributes[.type] as? FileAttributeType == .typeRegular,
              attributes[.ownerAccountID] as? UInt32 == getuid(),
              (attributes[.size] as? Int ?? Int.max) < 16384 else { throw Failure.unavailable }
        return try DeviceKey(dataRepresentation: Data(contentsOf: url), authenticationContext: context)
    }
    guard create, let control = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
                                                              [.privateKeyUsage, .userPresence], nil)
        else { throw Failure.unavailable }
    let key = try DeviceKey(accessControl: control, authenticationContext: context)
    try manager.createDirectory(at: directory, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
    try key.dataRepresentation.write(to: url, options: .withoutOverwriting)
    return key
}

guard let request = try? JSONDecoder().decode(Request.self, from: FileHandle.standardInput.readDataToEndOfFile()),
      let reason = request.reason else { exit(1) }
let context = LAContext()
context.touchIDAuthenticationAllowableReuseDuration = 0
if let encoded = request.verify {
    context.interactionNotAllowed = true
    guard let data = Data(base64Encoded: encoded),
          let signature = try? P256.Signing.ECDSASignature(rawRepresentation: data),
          let key = try? deviceKey(context, create: false),
          key.publicKey.isValidSignature(signature, for: request.message) else { exit(1) }
    print("verified")
    exit(0)
}
let persistent = request.purpose != "submit" && request.purpose != "publish"
guard !persistent || SecureEnclave.isAvailable else { exit(4) }
guard context.canEvaluatePolicy(.deviceOwnerAuthentication, error: nil) else { exit(3) }
context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: reason) { success, _ in
    DispatchQueue.main.async {
        guard success else { exit(2) }
        if persistent {
            context.interactionNotAllowed = true
            guard let key = try? deviceKey(context, create: true),
                  let signature = try? key.signature(for: request.message),
                  key.publicKey.isValidSignature(signature, for: request.message) else { exit(4) }
            print(signature.rawRepresentation.base64EncodedString())
        } else {
            print("authorized")
        }
        context.invalidate()
        exit(0)
    }
}
dispatchMain()
