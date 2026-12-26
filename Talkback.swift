// The Talkback window. It starts server.py, shows it, and stops it on quit.
import AVFoundation
import Cocoa
import WebKit

class App: NSObject, NSApplicationDelegate, WKScriptMessageHandlerWithReply, WKUIDelegate {
    var window: NSWindow!
    let server = Process()
    let toServer = Pipe()
    var web: WKWebView!
    var recorder: AVAudioRecorder?
    var meter: Timer?
    let recording = FileManager.default.temporaryDirectory.appendingPathComponent("talkback-\(getpid()).wav")

    // The page asks the window to record, because only the app may use the microphone.
    func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler reply: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.securityOrigin.host == "127.0.0.1" else { return reply(nil, "Not allowed.") }
        if let text = message.body as? String, text.hasPrefix("qr:") {
            return reply(qrCode(String(text.dropFirst(3))), nil)
        }
        if message.body as? String == "start" {
            AVCaptureDevice.requestAccess(for: .audio) { allowed in
                DispatchQueue.main.async {
                    guard allowed else {
                        return reply(nil, "Talkback can't use the microphone yet. Open System Settings, Privacy & Security, Microphone, and switch on Talkback.")
                    }
                    self.startRecording(reply)
                }
            }
        } else {
            recorder?.stop()
            recorder = nil
            meter?.invalidate()
            let sound = try? Data(contentsOf: recording)
            try? FileManager.default.removeItem(at: recording)
            reply(sound?.base64EncodedString(), sound == nil ? "There is no recording. Try again." : nil)
        }
    }

    // The Randomizer films you only after you click a time. macOS asks you the first time.
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(origin.host == "127.0.0.1" && frame.isMainFrame ? .grant : .deny)
    }

    func qrCode(_ text: String) -> String? {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else { return nil }
        filter.setValue(Data(text.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let image = filter.outputImage?.transformed(by: CGAffineTransform(scaleX: 8, y: 8)) else { return nil }
        return NSBitmapImageRep(ciImage: image).representation(using: .png, properties: [:])?.base64EncodedString()
    }

    func startRecording(_ reply: (Any?, String?) -> Void) {
        do {
            let r = try AVAudioRecorder(url: recording, settings: [
                AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 16000, AVNumberOfChannelsKey: 1,
                AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false, AVLinearPCMIsBigEndianKey: false])
            r.isMeteringEnabled = true
            guard r.record(forDuration: 90) else { return reply(nil, "The microphone did not start. Try again.") }
            recorder = r
            meter?.invalidate()
            meter = Timer.scheduledTimer(withTimeInterval: 0.08, repeats: true) { [weak self] _ in
                guard let self = self, let r = self.recorder else { return }
                r.updateMeters()
                let level = max(0, min(1, (r.averagePower(forChannel: 0) + 50) / 45))
                self.web.evaluateJavaScript("micLevel(\(level))", completionHandler: nil)
            }
            reply("ok", nil)
        } catch { reply(nil, "The microphone did not start. Try again.") }
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        makeMenu()
        let settings = WKWebViewConfiguration()
        settings.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "mic")
        settings.mediaTypesRequiringUserActionForPlayback = []
        web = WKWebView(frame: .zero, configuration: settings)
        web.uiDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1200, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Talkback"
        window.minSize = NSSize(width: 380, height: 480)
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("TalkbackStory")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        guard let folder = Bundle.main.object(forInfoDictionaryKey: "TalkbackFolder") as? String,
              let script = Bundle.main.path(forResource: "server", ofType: "py") else {
            return fail("A part of the app is missing. Ask Claude to build it again.")
        }
        let fromServer = Pipe()
        server.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        server.arguments = [script, folder, "--with-parent"]
        server.standardInput = toServer
        server.standardOutput = fromServer
        do { try server.run() } catch { return fail(error.localizedDescription) }
        DispatchQueue.global().async {
            let text = String(data: fromServer.fileHandleForReading.availableData, encoding: .utf8) ?? ""
            DispatchQueue.main.async {
                guard let port = Int(text.trimmingCharacters(in: .whitespacesAndNewlines)),
                      let url = URL(string: "http://127.0.0.1:\(port)/") else {
                    return self.fail("Talkback could not start. Ask Claude to look at it.")
                }
                self.web.load(URLRequest(url: url))
            }
        }
    }

    func fail(_ message: String) {
        let alert = NSAlert()
        alert.messageText = "Talkback did not open"
        alert.informativeText = message
        alert.runModal()
        NSApp.terminate(nil)
    }

    func makeMenu() {
        let bar = NSMenu()
        func add(_ title: String, _ items: [(String, Selector, String)]) {
            let menu = NSMenu(title: title)
            for (name, action, key) in items { menu.addItem(withTitle: name, action: action, keyEquivalent: key) }
            let item = NSMenuItem()
            item.submenu = menu
            bar.addItem(item)
        }
        add("Talkback", [("Quit Talkback", #selector(NSApplication.terminate(_:)), "q")])
        add("Edit", [("Undo", Selector(("undo:")), "z"), ("Cut", #selector(NSText.cut(_:)), "x"),
                     ("Copy", #selector(NSText.copy(_:)), "c"), ("Paste", #selector(NSText.paste(_:)), "v"),
                     ("Select All", #selector(NSText.selectAll(_:)), "a")])
        add("Window", [("Close", #selector(NSWindow.performClose(_:)), "w"),
                       ("Minimise", #selector(NSWindow.performMiniaturize(_:)), "m")])
        NSApp.mainMenu = bar
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ note: Notification) {
        try? FileManager.default.removeItem(at: recording)
        if server.isRunning { server.terminate() } }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
