// Courtside for macOS: starts the local API (python -m utility.desktop serve) and shows the site.
//
// Built by desktop/build.sh, which records the repository path in Info.plist.

import Cocoa
import WebKit
import UserNotifications
import SQLite3

struct Config {
    let repo: URL
    let python: String
    let port: Int
    let extraPath: String
    /// A shared build (desktop/package.sh): it installs itself into Application Support and keeps its own tools there.
    var portable = false
    var uv: String? = nil

    static let support = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Courtside")

    static func load() -> Config {
        let info = Bundle.main.infoDictionary ?? [:]
        let env = ProcessInfo.processInfo.environment
        if info["CourtsidePortable"] as? Bool == true && env["COURTSIDE_REPO"] == nil {
            let repo = support.appendingPathComponent("app")
            let tools = support.appendingPathComponent("tools")
            return Config(repo: repo, python: repo.appendingPathComponent("venv/bin/python").path,
                          port: info["CourtsidePort"] as? Int ?? 4310,
                          extraPath: [tools.appendingPathComponent("node/bin").path, tools.appendingPathComponent("uv").path].joined(separator: ":"),
                          portable: true, uv: tools.appendingPathComponent("uv/uv").path)
        }
        let repo = env["COURTSIDE_REPO"] ?? info["CourtsideRepoPath"] as? String ?? FileManager.default.currentDirectoryPath
        let repoURL = URL(fileURLWithPath: (repo as NSString).expandingTildeInPath)
        let venvPython = repoURL.appendingPathComponent("venv/bin/python").path
        let python = env["COURTSIDE_PYTHON"] ?? info["CourtsidePython"] as? String
            ?? (FileManager.default.isExecutableFile(atPath: venvPython) ? venvPython : "/usr/bin/python3")
        let port = Int(env["COURTSIDE_PORT"] ?? "") ?? info["CourtsidePort"] as? Int ?? 4310
        return Config(repo: repoURL, python: python, port: port, extraPath: info["CourtsideExtraPath"] as? String ?? "")
    }

    var base: URL { URL(string: "http://127.0.0.1:\(port)")! }
}

let logDirectory = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Courtside")
let logFile = logDirectory.appendingPathComponent("api.log")

// MARK: - API process

@MainActor
final class Server {
    let config: Config
    private var process: Process?
    private var adoptedPid: pid_t?
    private(set) var stopping = false
    var onExit: ((Int32) -> Void)?

    init(config: Config) { self.config = config }

    struct Version: Decodable { let desktop: Bool?; let pid: Int32?; let root: String?; let head: String? }

    func probe() async -> Version? {
        var request = URLRequest(url: config.base.appendingPathComponent("api/app/version"))
        request.timeoutInterval = 2
        guard let (data, response) = try? await URLSession.shared.data(for: request),
              (response as? HTTPURLResponse)?.statusCode == 200 else { return nil }
        return try? JSONDecoder().decode(Version.self, from: data)
    }

    /// Reuses a Courtside API already serving this repo (e.g. left behind by a crash); otherwise starts one.
    func start() async throws {
        stopping = false
        if let running = await probe() {
            guard running.desktop == true,
                  running.root.map({ URL(fileURLWithPath: $0).standardized == config.repo.standardized }) ?? false else {
                throw NSError(domain: "Courtside", code: 1, userInfo: [NSLocalizedDescriptionKey:
                    "Port \(config.port) is already used by another program. Quit it, or set a different CourtsidePort when building the app."])
            }
            adoptedPid = running.pid
            return
        }
        try FileManager.default.createDirectory(at: logDirectory, withIntermediateDirectories: true)
        let previous = logDirectory.appendingPathComponent("api.previous.log")
        try? FileManager.default.removeItem(at: previous)
        try? FileManager.default.moveItem(at: logFile, to: previous)
        FileManager.default.createFile(atPath: logFile.path, contents: nil)
        let log = try FileHandle(forWritingTo: logFile)

        var env = ProcessInfo.processInfo.environment
        // Apps launched from Finder get a minimal PATH; git, npm and node live elsewhere. A shared build uses only its own.
        let system = env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin"
        let paths = config.portable ? [config.extraPath, "/usr/bin:/bin:/usr/sbin:/sbin"] : [config.extraPath, "/opt/homebrew/bin", "/usr/local/bin", system]
        env["PATH"] = paths.filter { !$0.isEmpty }.joined(separator: ":")
        env["PYTHONUNBUFFERED"] = "1"
        if let uv = config.uv { env["COURTSIDE_UV"] = uv }

        if config.portable { try await bootstrap(env: env, log: log) }

        let process = Process()
        process.executableURL = URL(fileURLWithPath: config.python)
        process.arguments = ["-m", "utility.desktop", "serve", "--port", String(config.port)]
        process.currentDirectoryURL = config.repo
        process.environment = env
        process.standardOutput = log
        process.standardError = log
        process.terminationHandler = { [weak self] finished in
            let status = finished.terminationStatus
            Task { @MainActor in
                guard let self, !self.stopping else { return }
                self.process = nil
                self.onExit?(status)
            }
        }
        try process.run()
        self.process = process
    }

    /// Sets up (or repairs) a shared build's install before the API starts: desktop/bootstrap.sh, bundled with the app.
    private func bootstrap(env: [String: String], log: FileHandle) async throws {
        guard let script = Bundle.main.path(forResource: "bootstrap", ofType: "sh"),
              let seed = Bundle.main.path(forResource: "install-seed", ofType: "json") else {
            throw NSError(domain: "Courtside", code: 2, userInfo: [NSLocalizedDescriptionKey: "This copy of Courtside is missing its setup files. Ask for a new installer."])
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/zsh")
        process.arguments = [script, seed]
        process.environment = env
        process.standardOutput = log
        process.standardError = log
        let status: Int32 = try await withCheckedThrowingContinuation { continuation in
            process.terminationHandler = { continuation.resume(returning: $0.terminationStatus) }
            do { try process.run() } catch { continuation.resume(throwing: error) }
        }
        guard status == 0 else {
            throw NSError(domain: "Courtside", code: 3, userInfo: [NSLocalizedDescriptionKey:
                "Setting up Courtside didn't finish. Check your internet connection and try again."])
        }
    }

    func waitUntilReady(timeout: TimeInterval = 900) async -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if await probe() != nil { return true }
            if process == nil && adoptedPid == nil { return false }
            try? await Task.sleep(nanoseconds: 500_000_000)
        }
        return false
    }

    /// Stops the API and anything it started (it leads its own process group).
    func stop() {
        stopping = true
        guard let pid = process?.processIdentifier ?? adoptedPid else { return }
        if kill(-pid, SIGTERM) != 0 { kill(pid, SIGTERM) }
        let deadline = Date().addingTimeInterval(4)
        while Date() < deadline && kill(pid, 0) == 0 { usleep(100_000) }
        if kill(pid, 0) == 0 { kill(-pid, SIGKILL); kill(pid, SIGKILL) }
        process = nil
        adoptedPid = nil
    }
}

func logTail(lines: Int = 12) -> String {
    guard let data = try? Data(contentsOf: logFile), let text = String(data: data.suffix(16_000), encoding: .utf8) else { return "" }
    return text.split(separator: "\n", omittingEmptySubsequences: false).suffix(lines).joined(separator: "\n")
}

// MARK: - Script messages (weak so the content controller doesn't retain the delegate)

final class ScriptBridge: NSObject, WKScriptMessageHandler {
    weak var target: AppDelegate?
    init(_ target: AppDelegate) { self.target = target }
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let action = body["action"] as? String else { return }
        MainActor.assumeIsolated { target?.handle(action: action, body: body) }
    }
}

// MARK: - Fit the browser beside Pivot

/// Finds the Chrome or Safari window showing a streaming site and moves it with AppleScript (macOS asks once for
/// permission to control the browser). Bounds are AppleScript's: points from the top-left of the main screen.
enum BrowserFit {
    struct Window: Sendable { let bundle: String; let id: Int; let bounds: [Int] }

    static let browsers = [("com.google.Chrome", "active tab"), ("com.apple.Safari", "current tab")]
    static let queue = DispatchQueue(label: "local.courtside.browser-fit")

    static func run(_ source: String) -> String? {
        var error: NSDictionary?
        let result = NSAppleScript(source: source)?.executeAndReturnError(&error)
        return error == nil ? result?.stringValue : nil
    }

    /// The first window, in a running Chrome then Safari, whose current tab is on one of ``hosts``.
    static func find(hosts: [String]) -> Window? {
        let list = hosts.map { "\"\($0)\"" }.joined(separator: ", ")
        for (bundle, tab) in browsers where !NSRunningApplication.runningApplications(withBundleIdentifier: bundle).isEmpty {
            let script = """
            tell application id "\(bundle)"
                repeat with w in windows
                    try
                        set u to URL of \(tab) of w
                        repeat with h in {\(list)}
                            if u contains h then
                                set b to bounds of w
                                return ((id of w) as text) & "," & (item 1 of b as text) & "," & (item 2 of b as text) & "," & (item 3 of b as text) & "," & (item 4 of b as text)
                            end if
                        end repeat
                    end try
                end repeat
            end tell
            return ""
            """
            let parts = (run(script) ?? "").split(separator: ",").compactMap { Int($0) }
            if parts.count == 5 { return Window(bundle: bundle, id: parts[0], bounds: Array(parts[1...])) }
        }
        return nil
    }

    static func bounds(of window: Window) -> [Int]? {
        let text = run("""
        tell application id "\(window.bundle)"
            set b to bounds of (first window whose id is \(window.id))
            return (item 1 of b as text) & "," & (item 2 of b as text) & "," & (item 3 of b as text) & "," & (item 4 of b as text)
        end tell
        """) ?? ""
        let parts = text.split(separator: ",").compactMap { Int($0) }
        return parts.count == 4 ? parts : nil
    }

    @discardableResult
    static func set(_ window: Window, to bounds: [Int]) -> Bool {
        run("""
        tell application id "\(window.bundle)"
            set bounds of (first window whose id is \(window.id)) to {\(bounds.map(String.init).joined(separator: ", "))}
            return "ok"
        end tell
        """) == "ok"
    }

    /// AppleScript bounds for a Cocoa rect (bottom-left origin on the primary screen).
    static func scriptBounds(_ rect: NSRect) -> [Int] {
        let top = (NSScreen.screens.first?.frame.maxY ?? rect.maxY)
        return [Int(rect.minX.rounded()), Int((top - rect.maxY).rounded()), Int(rect.maxX.rounded()), Int((top - rect.minY).rounded())]
    }
}

// MARK: - Watch with Pivot panel

/// Pivot's slide-out panel: floats over other apps (full-screen video included) without taking focus from them,
/// and only becomes key when you click into it to type a clock.
final class PivotPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
}

/// The window's title-bar band. The web view fills the window (``.fullSizeContentView``) and takes every click, so
/// nothing was left to drag the window by; this transparent strip sits over the empty band the page reserves at its
/// top (``.desktop-app .app-header`` and ``.pivot-titlebar`` padding) and moves the window, or zooms it on a double
/// click as the system setting says. The traffic-light buttons stay above it.
final class WindowDragStrip: NSView {
    static let height: CGFloat = 28

    override var mouseDownCanMoveWindow: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func mouseDown(with event: NSEvent) {
        guard let window else { return }
        if event.clickCount == 2 {
            titleBarDoubleClick(window)
        } else {
            window.performDrag(with: event)
        }
    }

    /// ``content`` filling a new view, with the strip across its top edge.
    static func wrap(_ content: NSView) -> NSView {
        let container = NSView(frame: NSRect(x: 0, y: 0, width: 800, height: 600))
        content.frame = container.bounds
        content.autoresizingMask = [.width, .height]
        container.addSubview(content)
        let strip = WindowDragStrip(frame: NSRect(x: 0, y: container.bounds.height - height,
                                                  width: container.bounds.width, height: height))
        strip.autoresizingMask = [.width, .minYMargin]
        container.addSubview(strip)
        return container
    }
}

/// A web view that remembers its latest mouse-down, so the page can ask to drag the window by its header
/// (``handle(action: "drag")``): a click on empty header space sends that message while the button is still down,
/// and ``NSWindow.performDrag`` takes over from that event.
final class CourtsideWebView: WKWebView {
    static var lastMouseDown: NSEvent?

    override func mouseDown(with event: NSEvent) {
        Self.lastMouseDown = event
        super.mouseDown(with: event)
    }
}

/// The double-click action the user chose for title bars (System Settings > Desktop & Dock).
func titleBarDoubleClick(_ window: NSWindow) {
    switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") {
    case "Minimize": window.miniaturize(nil)
    case "None": break
    default: window.zoom(nil)
    }
}

// MARK: - App

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, UNUserNotificationCenterDelegate {
    let config = Config.load()
    lazy var server = Server(config: config)
    var window: NSWindow!
    var webView: WKWebView!
    var showingSite = false
    var pendingURL: URL?
    var tailTimer: Timer?
    var downloads: [ObjectIdentifier: URL] = [:]
    // Watch with Pivot: the menu bar icon appears once you open or watch a live game.
    var statusItem: NSStatusItem?
    var watching: (gameid: String, title: String)?
    var pivotPanel: PivotPanel?
    var pivotWebView: WKWebView?
    var pivotGame: String?
    var pivotShown = false
    /// The browser window Pivot resized, its original bounds, and the bounds Pivot gave it.
    var fittedBrowser: (window: BrowserFit.Window, original: [Int], fitted: [Int])?

    func applicationWillFinishLaunching(_ notification: Notification) {
        // Set before launch finishes so a click on a notification that opened the app is delivered here.
        UNUserNotificationCenter.current().delegate = self
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMenu()
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = true
        let controller = configuration.userContentController
        controller.add(ScriptBridge(self), name: "courtside")
        controller.addUserScript(WKUserScript(source: """
            window.print = () => window.webkit.messageHandlers.courtside.postMessage({ action: "print" });
            """, injectionTime: .atDocumentStart, forMainFrameOnly: false))

        webView = CourtsideWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = true
        webView.allowsMagnification = true
        if #available(macOS 13.3, *) { webView.isInspectable = true }
        webView.setValue(false, forKey: "drawsBackground")

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1440, height: 920),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                          backing: .buffered, defer: false)
        window.title = "Courtside"
        window.titlebarAppearsTransparent = true
        window.backgroundColor = NSColor(red: 0.04, green: 0.04, blue: 0.05, alpha: 1)
        window.minSize = NSSize(width: 720, height: 480)
        window.contentView = WindowDragStrip.wrap(webView)
        window.center()
        window.setFrameAutosaveName("CourtsideMain")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        server.onExit = { [weak self] status in self?.serverExited(status) }
        launch()
        // Keep the background notifier pointed at this copy of the app (it moves when the app is rebuilt or reinstalled).
        if Notifier.settings(config: config)?.enabled == true { Notifier.installAgent() }
    }

    // While you're watching a game, closing the window keeps Courtside in the menu bar (like Docker).
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { statusItem == nil }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag { window.makeKeyAndOrderFront(nil) }
        return true
    }
    func applicationWillTerminate(_ notification: Notification) { server.stop() }

    // MARK: Startup

    func launch(target: URL? = nil, message: String? = nil) {
        showingSite = false
        showSplash(message: message)
        let shownAt = Date()
        startTail()
        Task {
            do {
                try await server.start()
                if await server.waitUntilReady() {
                    stopTail()
                    // Let the intro finish (a fast restart would otherwise flash it), then fade it out.
                    let wait = max(0, 1.9 - Date().timeIntervalSince(shownAt))
                    try? await Task.sleep(nanoseconds: UInt64(wait * 1_000_000_000))
                    _ = try? await webView.evaluateJavaScript("window.finish && finish()")
                    try? await Task.sleep(nanoseconds: 480_000_000)
                    showingSite = true
                    webView.load(URLRequest(url: target ?? pendingURL ?? config.base))
                    pendingURL = nil
                } else if !server.stopping {
                    serverExited(nil)
                }
            } catch {
                stopTail()
                showError(error.localizedDescription)
            }
        }
    }

    func serverExited(_ status: Int32?) {
        stopTail()
        let reason = status.map { "The Courtside API stopped (exit code \($0))." } ?? "The Courtside API didn't start in time."
        showError(reason)
    }

    func startTail() {
        tailTimer?.invalidate()
        tailTimer = Timer.scheduledTimer(withTimeInterval: 0.6, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.setLog(logTail(lines: 40)) }
        }
    }

    func stopTail() { tailTimer?.invalidate(); tailTimer = nil }

    func setLog(_ text: String) {
        guard !showingSite, let data = try? JSONEncoder().encode(text), let json = String(data: data, encoding: .utf8) else { return }
        webView.evaluateJavaScript("window.setLog && setLog(\(json))")
    }

    func showStatus(title: String, detail: String, error: Bool = false) {
        func esc(_ s: String) -> String {
            s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;").replacingOccurrences(of: ">", with: "&gt;")
        }
        let actions = error ? """
            <div class="actions"><button onclick="post('retry')">Try again</button><button class="ghost" onclick="post('openLog')">Open log</button></div>
            """ : "<div class=\"spinner\"></div>"
        let html = """
        <!doctype html><html><head><meta charset="utf-8"><style>
        :root { color-scheme: dark; }
        body { margin: 0; height: 100vh; display: grid; place-items: center; background: #0a0a0c; color: #f5f5f7;
               font: 14px/1.5 -apple-system, BlinkMacSystemFont, sans-serif; -webkit-user-select: none; }
        main { width: min(560px, 86vw); }
        h1 { font-size: 22px; font-weight: 600; letter-spacing: -0.02em; margin: 0 0 6px; }
        p { color: #a7a7ae; margin: 0 0 20px; }
        pre { background: #151517; border-radius: 10px; padding: 12px 14px; color: #86868d; font: 11.5px/1.5 ui-monospace, Menlo, monospace;
              white-space: pre-wrap; word-break: break-word; max-height: 40vh; overflow: auto; -webkit-user-select: text; min-height: 1.5em; }
        .spinner { width: 22px; height: 22px; border-radius: 50%; border: 2.5px solid #2a2a2e; border-top-color: #ff8a3d;
                   animation: spin .8s linear infinite; margin-bottom: 20px; }
        @keyframes spin { to { transform: rotate(360deg); } }
        .actions { display: flex; gap: 8px; margin-bottom: 20px; }
        button { font: inherit; font-weight: 600; border: 0; border-radius: 999px; padding: 7px 16px; background: #ff8a3d; color: #1a0d03; cursor: pointer; }
        button.ghost { background: rgb(255 255 255 / .08); color: #f5f5f7; }
        .error h1 { color: #ff7a70; }
        </style></head><body><main class="\(error ? "error" : "")">
        \(actions)<h1>\(esc(title))</h1><p>\(esc(detail))</p><pre id="log">\(esc(logTail(lines: error ? 30 : 6)))</pre>
        <script>
        const post = (action) => window.webkit.messageHandlers.courtside.postMessage({ action });
        window.setLog = (text) => { const el = document.getElementById("log"); el.textContent = text; el.scrollTop = el.scrollHeight; };
        </script></main></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    /// The branded launch screen: the scoreboard C lights up over faint court lines, the wordmark rises, and a slim
    /// progress line runs while plain-language stages (read from the API log, never shown raw) say what is happening.
    func showSplash(message: String? = nil) {
        let initial = (try? JSONEncoder().encode(message ?? "")).flatMap { String(data: $0, encoding: .utf8) } ?? "\"\""
        let letters = Array("Courtside").enumerated().map { "<span style=\"--i:\($0.offset)\">\($0.element)</span>" }.joined()
        let html = """
        <!doctype html><html><head><meta charset="utf-8"><style>
        :root { color-scheme: dark; --accent: #ff8a3d; --bg: #0a0a0c; --ease: cubic-bezier(.22, 1, .36, 1); }
        * { box-sizing: border-box; }
        html, body { margin: 0; height: 100%; background: var(--bg); color: #f5f5f7; overflow: hidden;
                     font: 14px/1.5 -apple-system, BlinkMacSystemFont, "SF Pro Display", sans-serif; -webkit-user-select: none; cursor: default; }
        body { display: grid; place-items: center; }
        body { background: radial-gradient(ellipse 48% 54% at 50% 37%, #241b18, transparent 80%), #090a0e; }
        .floor { position: fixed; inset: 0; perspective: 85vh; pointer-events: none;
                 -webkit-mask-image: radial-gradient(ellipse 75% 40% at 50% 66%, transparent 14%, #000 56%, transparent); }
        .court { position: absolute; width: 114vw; height: 60vw; left: -7vw; top: calc(65% - 30vw);
                 transform: rotateX(62deg); animation: settle 1.65s var(--ease); fill: none; stroke: #ffab6828; stroke-width: 1.6; }
        @keyframes settle { from { transform: rotateX(76deg) translateZ(-70px); opacity: 0; } }
        main { position: relative; display: flex; flex-direction: column; align-items: center; transition: opacity .42s ease, transform .42s var(--ease), filter .42s ease; }
        main.out { opacity: 0; transform: scale(1.04); filter: blur(6px); }
        .logo { width: min(112px, 21vh); margin-bottom: 25px; overflow: visible; }
        .logo .dark { fill: #fff; opacity: .13; animation: switch .5s .1s backwards; }
        .logo .lit, .logo .test { fill: #ff6a2b; }
        .logo .lit { animation: light .5s calc(.1s + var(--i) * 45ms) linear backwards; }
        .logo .test { opacity: 0; animation: lamp 1.05s calc(.1s + var(--i) * 45ms) linear; }
        /* A scoreboard switching on: every segment lights, one dip each, then the three the C doesn't need go out. */
        @keyframes switch { from { opacity: 0; } }
        @keyframes light { 0% { opacity: 0; } 35% { opacity: 1; } 55% { opacity: .5; } 100% { opacity: 1; } }
        @keyframes lamp { 0% { opacity: 0; } 17% { opacity: 1; } 26% { opacity: .5; } 48%, 72% { opacity: 1; } 100% { opacity: 0; } }
        h1 { margin: 0; font-size: 46px; font-weight: 650; letter-spacing: -0.035em; line-height: 1; display: flex; overflow: hidden; padding-bottom: 4px; }
        h1 span { display: inline-block; opacity: 0; transform: translateY(105%); animation: rise .8s calc(.75s + var(--i) * 45ms) var(--ease) forwards; }
        .tag { margin: 12px 0 0; font-size: 12px; font-weight: 600; letter-spacing: .22em; text-transform: uppercase; color: rgb(255 255 255 / .68);
               opacity: 0; animation: fade .9s 1.3s var(--ease) forwards; }
        .progress { position: relative; width: 168px; height: 2px; margin-top: 44px; border-radius: 2px; background: rgb(255 255 255 / .07); overflow: hidden;
                    opacity: 0; animation: fade .8s 1.45s var(--ease) forwards; }
        .progress::after { content: ""; position: absolute; inset: 0; width: 42%; border-radius: inherit;
                           background: linear-gradient(90deg, transparent, var(--accent), transparent); animation: sweep 1.5s ease-in-out infinite; }
        .stage { position: relative; height: 20px; margin-top: 16px; width: 320px; text-align: center; font-size: 13px; color: rgb(255 255 255 / .55);
                 opacity: 0; animation: fade .8s 1.55s var(--ease) forwards; }
        .stage span { position: absolute; inset: 0; transition: opacity .45s ease, transform .45s var(--ease); }
        .stage span.leave { opacity: 0; transform: translateY(-8px); }
        .stage span.enter { opacity: 0; transform: translateY(8px); }
        .hint { position: fixed; bottom: 36px; left: 0; right: 0; text-align: center; font-size: 12px; color: rgb(255 255 255 / .32);
                opacity: 0; transition: opacity 1s ease; }
        .hint.show { opacity: 1; }
        @keyframes fade { to { opacity: 1; } }
        @keyframes rise { to { opacity: 1; transform: translateY(0); } }
        @keyframes sweep { from { transform: translateX(-110%); } to { transform: translateX(250%); } }
        @media (prefers-reduced-motion: reduce) {
          *, *::before, *::after { animation-duration: .01ms !important; animation-delay: 0s !important; animation-iteration-count: 1 !important; transition: none !important; }
          .progress::after { left: 29%; animation: none !important; }
        }
        </style></head><body>
        <div class="floor" aria-hidden="true">
          <svg class="court" viewBox="0 0 940 500">
            <defs>
              <pattern id="grid" width="25" height="25" patternUnits="userSpaceOnUse">
                <path d="M0 25V0H25" stroke="#ffbd821c"/>
              </pattern>
              <g id="key">
                <path d="M0 190H190V310H0 M0 35H98A221 221 0 0 1 98 465H0 M40 220V280"/>
                <circle cx="190" cy="250" r="60"/><circle cx="52" cy="250" r="8"/>
              </g>
            </defs>
            <rect width="940" height="500" fill="url(#grid)"/>
            <use href="#key"/><use href="#key" transform="translate(940 0) scale(-1 1)"/>
            <path d="M470 0V500"/><circle cx="470" cy="250" r="60"/>
          </svg>
        </div>
        <main id="main">
          <svg class="logo" viewBox="-41 -41 82 82" aria-hidden="true">
            <g transform="skewX(-10)">
              <path class="dark" d="M21 -31.5l5.5 5.5v19l-5.5 5.5 -5.5 -5.5v-19zM-19.5 0l5.5 -5.5h28l5.5 5.5 -5.5 5.5h-28zM21 1.5l5.5 5.5v19l-5.5 5.5 -5.5 -5.5v-19z"/>
              <path class="lit" style="--i:0" d="M-19.5 -33l5.5 -5.5h28l5.5 5.5 -5.5 5.5h-28z"/>
              <path class="test" style="--i:1" d="M21 -31.5l5.5 5.5v19l-5.5 5.5 -5.5 -5.5v-19z"/>
              <path class="lit" style="--i:2" d="M-21 -31.5l5.5 5.5v19l-5.5 5.5 -5.5 -5.5v-19z"/>
              <path class="test" style="--i:3" d="M-19.5 0l5.5 -5.5h28l5.5 5.5 -5.5 5.5h-28z"/>
              <path class="lit" style="--i:4" d="M-21 1.5l5.5 5.5v19l-5.5 5.5 -5.5 -5.5v-19z"/>
              <path class="test" style="--i:5" d="M21 1.5l5.5 5.5v19l-5.5 5.5 -5.5 -5.5v-19z"/>
              <path class="lit" style="--i:6" d="M-19.5 33l5.5 -5.5h28l5.5 5.5 -5.5 5.5h-28z"/>
            </g>
          </svg>
          <h1 aria-label="Courtside">\(letters)</h1>
          <p class="tag">College basketball, studied</p>
          <div class="progress" role="progressbar" aria-label="Starting Courtside"></div>
          <div class="stage" aria-live="polite"><span id="stage">Warming up</span></div>
        </main>
        <p class="hint" id="hint">The first launch builds everything and can take a minute or two.</p>
        <script>
        // Plain-language stages, matched against the startup log (latest stage wins; it never goes backwards).
        const stages = [
          [/Downloading tools/, "Downloading tools"],
          [/Downloading Courtside/, "Downloading Courtside"],
          [/Setting up Python/, "Setting up Python"],
          [/Installing packages/, "Installing packages"],
          [/Loading the season data/, "Unpacking the season"],
          [/Python requirements changed|pip install/, "Updating packages"],
          [/Installing frontend packages|npm (ci|install)/, "Installing packages"],
          [/Building the frontend|npm run build|vite/i, "Building the app"],
          [/Starting the API/, "Starting the engine"],
          [/Serving Flask app|Running on|read_sql/, "Loading the season"],
          [/GET \\/api/, "Almost ready"],
        ];
        let reached = -1, current = "Warming up";
        function say(text) {
          if (!text || text === current) return;
          current = text;
          const old = document.getElementById("stage");
          const next = document.createElement("span");
          next.className = "enter"; next.textContent = text;
          old.removeAttribute("id"); old.classList.add("leave");
          old.parentNode.appendChild(next);
          requestAnimationFrame(() => requestAnimationFrame(() => { next.classList.remove("enter"); next.id = "stage"; }));
          setTimeout(() => old.remove(), 500);
        }
        window.setLog = (text) => {
          stages.forEach(([pattern, label], index) => { if (index > reached && pattern.test(text)) { reached = index; } });
          if (reached >= 0) say(stages[reached][1]);
          if (reached >= 0 && reached <= 7) document.getElementById("hint").classList.add("show");
        };
        window.finish = () => document.getElementById("main").classList.add("out");
        const initial = \(initial);
        if (initial) say(initial);
        setTimeout(() => document.getElementById("hint").classList.add("show"), 12000);
        </script></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    func showError(_ message: String) {
        showingSite = false
        showStatus(title: "Courtside couldn't start", detail: message + " The end of the log is below.", error: true)
    }

    func handle(action: String, body: [String: Any] = [:]) {
        switch action {
        case "drag":
            // Only while the press that sent it is still held: a late message must not start a drag on its own.
            if let event = CourtsideWebView.lastMouseDown, let window = event.window, NSEvent.pressedMouseButtons & 1 == 1 {
                window.performDrag(with: event)
            }
        case "titlebar-double-click":
            if let window = CourtsideWebView.lastMouseDown?.window { titleBarDoubleClick(window) }
        case "notifications":
            let enabled = body["enabled"] as? Bool ?? false
            if !enabled {
                Notifier.removeAgent()
                replyNotifications()
                return
            }
            UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound, .badge]) { [weak self] granted, _ in
                if granted { Notifier.installAgent() }
                Task { @MainActor in self?.replyNotifications() }
            }
        case "notificationStatus": replyNotifications()
        case "testNotification":
            Notifier.post(id: "test-\(Date().timeIntervalSince1970)", title: "Upset alert", subtitle: "Clemson 61, No. 5 Duke 55",
                          body: "7:42 left in the 2nd half. This is how Courtside alerts will look.", thread: "test") { _ in }
        case "retry": server.stop(); launch()
        case "openLog": NSWorkspace.shared.open(logFile)
        case "print": printPage()
        case "watching":
            if let id = body["gameid"] as? String { setWatching(gameid: id, title: body["title"] as? String ?? "This game") }
        case "openPivot":
            if let id = body["gameid"] as? String {
                setWatching(gameid: id, title: body["title"] as? String ?? "This game")
                showPivot()
            }
        case "closePivot": hidePivot()
        case "pivotScore": setStatusScore(body["score"] as? String)
        default: break
        }
    }

    /// Tells the Settings page whether macOS allows Courtside's notifications and whether the background job is installed.
    func replyNotifications() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let status: String
            switch settings.authorizationStatus {
            case .authorized, .provisional: status = "authorized"
            case .denied: status = "denied"
            default: status = "not_determined"
            }
            let agent = Notifier.agentInstalled()
            Task { @MainActor in
                self?.webView.evaluateJavaScript("""
                    window.dispatchEvent(new CustomEvent("courtside-notifications", { detail: { status: "\(status)", agent: \(agent) } }))
                    """)
            }
        }
    }

    // Alerts show even while Courtside is open; clicking one opens the page it points to.
    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                            withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .list, .sound])
    }

    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                            withCompletionHandler completionHandler: @escaping () -> Void) {
        let path = response.notification.request.content.userInfo["path"] as? String ?? "/today"
        Task { @MainActor in
            NSApp.activate(ignoringOtherApps: true)
            window.makeKeyAndOrderFront(nil)
            let url = URL(string: path, relativeTo: config.base)?.absoluteURL ?? config.base
            if showingSite { webView.load(URLRequest(url: url)) } else { pendingURL = url }
            completionHandler()
        }
    }

    // MARK: Menu

    func buildMenu() {
        let main = NSMenu()
        func submenu(_ title: String, _ items: [NSMenuItem]) {
            let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            let menu = NSMenu(title: title)
            items.forEach(menu.addItem)
            item.submenu = menu
            main.addItem(item)
        }
        func item(_ title: String, _ action: Selector?, _ key: String = "", _ modifiers: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
            item.keyEquivalentModifierMask = modifiers
            return item
        }
        submenu("Courtside", [
            item("About Courtside", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            item("Settings…", #selector(openSettings), ","),
            item("Check for Updates…", #selector(openUpdates)),
            .separator(),
            item("Restart API", #selector(restartServer)),
            item("Show API Log", #selector(showLog)),
            .separator(),
            item("Hide Courtside", #selector(NSApplication.hide(_:)), "h"),
            item("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            item("Show All", #selector(NSApplication.unhideAllApplications(_:))),
            .separator(),
            item("Quit Courtside", #selector(NSApplication.terminate(_:)), "q"),
        ])
        submenu("File", [
            item("Print…", #selector(printPage), "p"),
            item("Close Window", #selector(NSWindow.performClose(_:)), "w"),
        ])
        submenu("Edit", [
            item("Undo", Selector(("undo:")), "z"),
            item("Redo", Selector(("redo:")), "z", [.command, .shift]),
            .separator(),
            item("Cut", #selector(NSText.cut(_:)), "x"),
            item("Copy", #selector(NSText.copy(_:)), "c"),
            item("Paste", #selector(NSText.paste(_:)), "v"),
            item("Select All", #selector(NSText.selectAll(_:)), "a"),
            .separator(),
            item("Find…", #selector(NSTextView.performFindPanelAction(_:)), "f"),
        ])
        submenu("View", [
            item("Reload", #selector(reload), "r"),
            item("Back", #selector(goBack), "["),
            item("Forward", #selector(goForward), "]"),
            item("Home", #selector(goHome), "h", [.command, .shift]),
            .separator(),
            item("Actual Size", #selector(zoomReset), "0"),
            item("Zoom In", #selector(zoomIn), "="),
            item("Zoom Out", #selector(zoomOut), "-"),
            .separator(),
            item("Watch with Pivot", #selector(togglePivot), "p", [.command, .shift]),
            .separator(),
            item("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ])
        let windowMenu = NSMenuItem(title: "Window", action: nil, keyEquivalent: "")
        windowMenu.submenu = NSMenu(title: "Window")
        windowMenu.submenu?.addItem(item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"))
        windowMenu.submenu?.addItem(item("Zoom", #selector(NSWindow.performZoom(_:))))
        main.addItem(windowMenu)
        NSApp.windowsMenu = windowMenu.submenu
        NSApp.mainMenu = main
    }

    func open(path: String) {
        let url = URL(string: path, relativeTo: config.base)!.absoluteURL
        if showingSite { webView.load(URLRequest(url: url)) } else { pendingURL = url }
    }

    @objc func openSettings() { open(path: "/settings") }
    @objc func openUpdates() { open(path: "/settings#updates") }
    @objc func goHome() { open(path: "/") }
    @objc func reload() { if showingSite { webView.reload() } else { launch() } }
    @objc func goBack() { webView.goBack() }
    @objc func goForward() { webView.goForward() }
    @objc func zoomReset() { webView.pageZoom = 1 }
    @objc func zoomIn() { webView.pageZoom = min(3, webView.pageZoom + 0.1) }
    @objc func zoomOut() { webView.pageZoom = max(0.5, webView.pageZoom - 0.1) }
    @objc func showLog() { NSWorkspace.shared.open(logFile) }
    @objc func restartServer() {
        let current = showingSite ? webView.url : nil
        server.stop()
        launch(target: current)
    }

    // MARK: Watch with Pivot

    var pivotSideLeft: Bool {
        get { UserDefaults.standard.string(forKey: "pivotSide") == "left" }
        set { UserDefaults.standard.set(newValue ? "left" : "right", forKey: "pivotSide") }
    }

    func setWatching(gameid: String, title: String) {
        let changed = watching?.gameid != gameid
        watching = (gameid, title)
        if statusItem == nil {
            let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
            if let button = item.button {
                let image = NSImage(systemSymbolName: "basketball.fill", accessibilityDescription: "Courtside")
                image?.isTemplate = true
                button.image = image
                button.imagePosition = .imageLeading
                button.toolTip = "Courtside · Watch with Pivot"
            }
            statusItem = item
        }
        if changed { setStatusScore(nil) }
        rebuildStatusMenu()
        // Watching a different game while the panel is out: switch it over.
        if changed, pivotShown { loadPivot(gameid) }
    }

    func rebuildStatusMenu() {
        guard let statusItem else { return }
        let menu = NSMenu()
        let header = NSMenuItem(title: watching?.title ?? "No game", action: nil, keyEquivalent: "")
        header.isEnabled = false
        menu.addItem(header)
        menu.addItem(.separator())
        let toggle = NSMenuItem(title: pivotShown ? "Hide Pivot" : "Watch with Pivot", action: #selector(togglePivot), keyEquivalent: "p")
        toggle.keyEquivalentModifierMask = [.command, .shift]
        toggle.target = self
        menu.addItem(toggle)
        let fit = NSMenuItem(title: "Fit Browser Beside Pivot", action: #selector(toggleFitBrowser), keyEquivalent: "")
        fit.target = self
        fit.state = fitBrowserEnabled ? .on : .off
        menu.addItem(fit)
        let side = NSMenuItem(title: pivotSideLeft ? "Move Pivot to the Right" : "Move Pivot to the Left", action: #selector(switchPivotSide), keyEquivalent: "")
        side.target = self
        menu.addItem(side)
        menu.addItem(.separator())
        let open = NSMenuItem(title: "Open Game in Courtside", action: #selector(openWatchedGame), keyEquivalent: "")
        open.target = self
        menu.addItem(open)
        let stop = NSMenuItem(title: "Stop Watching", action: #selector(stopWatching), keyEquivalent: "")
        stop.target = self
        menu.addItem(stop)
        statusItem.menu = menu
    }

    /// The score at your synced moment, next to the icon.
    func setStatusScore(_ score: String?) {
        guard let button = statusItem?.button else { return }
        guard let score, !score.isEmpty else { button.attributedTitle = NSAttributedString(string: ""); return }
        button.attributedTitle = NSAttributedString(string: " " + score, attributes: [
            .font: NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .medium),
        ])
    }

    func makePivotPanel() -> PivotPanel {
        let panel = PivotPanel(contentRect: NSRect(x: 0, y: 0, width: 380, height: 760),
                               styleMask: [.titled, .closable, .resizable, .fullSizeContentView, .nonactivatingPanel],
                               backing: .buffered, defer: false)
        panel.title = "Pivot"
        panel.titleVisibility = .hidden
        panel.titlebarAppearsTransparent = true
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true
        // Above full-screen video, on every Space, and out of the Cmd-` cycle.
        panel.level = .statusBar
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.isMovableByWindowBackground = true
        panel.minSize = NSSize(width: 320, height: 420)
        panel.backgroundColor = NSColor(red: 0.04, green: 0.04, blue: 0.05, alpha: 1)
        panel.delegate = self
        panel.isReleasedWhenClosed = false

        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.userContentController.add(ScriptBridge(self), name: "courtside")
        let web = CourtsideWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        if #available(macOS 13.3, *) { web.isInspectable = true }
        panel.contentView = WindowDragStrip.wrap(web)
        pivotWebView = web
        return panel
    }

    func loadPivot(_ gameid: String) {
        guard let web = pivotWebView else { return }
        let path = "/pivot/" + (gameid.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed.subtracting(CharacterSet(charactersIn: "/"))) ?? gameid)
        web.load(URLRequest(url: URL(string: path, relativeTo: config.base)!.absoluteURL))
        pivotGame = gameid
    }

    /// The panel's resting frame: full height of the screen you're on, along the chosen edge.
    func pivotFrame(on screen: NSScreen, width: CGFloat) -> NSRect {
        let visible = screen.visibleFrame, margin: CGFloat = 10
        let x = pivotSideLeft ? visible.minX + margin : visible.maxX - width - margin
        return NSRect(x: x, y: visible.minY + margin, width: width, height: visible.height - 2 * margin)
    }

    func pivotScreen() -> NSScreen {
        let mouse = NSEvent.mouseLocation
        return NSScreen.screens.first { NSMouseInRect(mouse, $0.frame, false) } ?? NSScreen.main ?? NSScreen.screens[0]
    }

    func showPivot() {
        guard let watching else { return }
        let panel = pivotPanel ?? makePivotPanel()
        pivotPanel = panel
        if pivotGame != watching.gameid { loadPivot(watching.gameid) }
        let screen = pivotScreen()
        let width = pivotShown ? panel.frame.width : max(panel.minSize.width, min(panel.frame.width, 420))
        let target = pivotFrame(on: screen, width: width)
        if !pivotShown {
            // Start just past the edge and slide in.
            var start = target
            start.origin.x += pivotSideLeft ? -(width + 20) : width + 20
            panel.setFrame(start, display: false)
            panel.alphaValue = 0
            panel.orderFrontRegardless()
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.38
                context.timingFunction = CAMediaTimingFunction(controlPoints: 0.22, 1, 0.36, 1)
                panel.animator().setFrame(target, display: true)
                panel.animator().alphaValue = 1
            }
        } else {
            panel.orderFrontRegardless()
        }
        pivotShown = true
        rebuildStatusMenu()
        fitBrowser(beside: target, on: screen)
    }

    func hidePivot() {
        guard let panel = pivotPanel, pivotShown else { return }
        pivotShown = false
        rebuildStatusMenu()
        restoreBrowser()
        var end = panel.frame
        end.origin.x += pivotSideLeft ? -(end.width + 20) : end.width + 20
        NSAnimationContext.runAnimationGroup({ context in
            context.duration = 0.28
            context.timingFunction = CAMediaTimingFunction(name: .easeIn)
            panel.animator().setFrame(end, display: true)
            panel.animator().alphaValue = 0
        }, completionHandler: { [weak self] in
            MainActor.assumeIsolated { if self?.pivotShown == false { panel.orderOut(nil) } }
        })
    }

    // The panel's close button slides it away instead of destroying it (your sync is kept).
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if sender === pivotPanel { hidePivot(); return false }
        return true
    }

    @objc func togglePivot() {
        if pivotShown { hidePivot(); return }
        if watching == nil, showingSite, let path = webView.url?.path, path.hasPrefix("/games/") {
            // From the app's own menu on a game page: watch that game.
            let id = String(path.dropFirst("/games/".count))
            setWatching(gameid: id.removingPercentEncoding ?? id, title: window.title)
        }
        showPivot()
    }

    @objc func switchPivotSide() {
        pivotSideLeft.toggle()
        if let panel = pivotPanel, pivotShown {
            let screen = panel.screen ?? pivotScreen()
            let target = pivotFrame(on: screen, width: panel.frame.width)
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.3
                panel.animator().setFrame(target, display: true)
            }
            fitBrowser(beside: target, on: screen)
        }
        rebuildStatusMenu()
    }

    // MARK: Fit the browser

    var fitBrowserEnabled: Bool {
        get { UserDefaults.standard.object(forKey: "pivotFitBrowser") as? Bool ?? true }
        set { UserDefaults.standard.set(newValue, forKey: "pivotFitBrowser") }
    }

    @objc func toggleFitBrowser() {
        fitBrowserEnabled.toggle()
        if fitBrowserEnabled, pivotShown, let panel = pivotPanel {
            fitBrowser(beside: panel.frame, on: panel.screen ?? pivotScreen())
        } else if !fitBrowserEnabled {
            restoreBrowser()
        }
        rebuildStatusMenu()
    }

    /// Resize the streaming window to fill the rest of ``screen`` beside the panel at ``panelFrame``. A full-screen
    /// window is left as it is (Pivot floats over it); the window's own size is remembered for ``restoreBrowser``.
    func fitBrowser(beside panelFrame: NSRect, on screen: NSScreen) {
        guard fitBrowserEnabled else { return }
        let visible = screen.visibleFrame, full = screen.frame, gap: CGFloat = 8
        var area = visible
        if pivotSideLeft { area.origin.x = panelFrame.maxX + gap; area.size.width = visible.maxX - area.minX }
        else { area.size.width = panelFrame.minX - gap - visible.minX }
        guard area.width > 400 else { return }
        let target = BrowserFit.scriptBounds(area)
        let fullBounds = BrowserFit.scriptBounds(full)
        let known = fittedBrowser
        let hosts = Array(Self.watchHosts)
        BrowserFit.queue.async {
            // The window Pivot fitted before, if it's still open; otherwise look for the streaming window again.
            var window = known?.window, current = window.flatMap(BrowserFit.bounds(of:)), original = known?.original
            if current == nil {
                window = BrowserFit.find(hosts: hosts)
                current = window?.bounds
                original = nil
            }
            guard let window, let current else { return }
            // Full screen: the window covers the whole display, menu bar included.
            let isFull = current[0] <= fullBounds[0] && current[1] <= fullBounds[1] && current[2] >= fullBounds[2] && current[3] >= fullBounds[3]
            guard !isFull, BrowserFit.set(window, to: target) else { return }
            let saved = original ?? current
            DispatchQueue.main.async { MainActor.assumeIsolated { self.fittedBrowser = (window, saved, target) } }
        }
    }

    /// Put the browser back as it was, unless you've moved or resized it since Pivot fitted it.
    func restoreBrowser() {
        guard let fitted = fittedBrowser else { return }
        fittedBrowser = nil
        BrowserFit.queue.async {
            guard let current = BrowserFit.bounds(of: fitted.window), current == fitted.fitted else { return }
            BrowserFit.set(fitted.window, to: fitted.original)
        }
    }

    // Resizing the panel by hand refits the browser.
    func windowDidEndLiveResize(_ notification: Notification) {
        guard let panel = pivotPanel, (notification.object as? NSWindow) === panel, pivotShown else { return }
        fitBrowser(beside: panel.frame, on: panel.screen ?? pivotScreen())
    }

    @objc func openWatchedGame() {
        guard let watching else { return }
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        open(path: "/games/" + (watching.gameid.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed.subtracting(CharacterSet(charactersIn: "/"))) ?? watching.gameid))
    }

    @objc func stopWatching() {
        hidePivot()
        watching = nil
        if let statusItem { NSStatusBar.system.removeStatusItem(statusItem) }
        statusItem = nil
        // With the window already closed there's nothing left on screen: quit as before.
        if !window.isVisible { NSApp.terminate(nil) }
    }

    @objc func printPage() {
        let info = NSPrintInfo.shared
        info.horizontalPagination = .automatic
        info.verticalPagination = .automatic
        info.isVerticallyCentered = false
        let operation = webView.printOperation(with: info)
        operation.showsPrintPanel = true
        operation.showsProgressPanel = true
        operation.view?.frame = webView.bounds
        operation.runModal(for: window, delegate: nil, didRun: nil, contextInfo: nil)
    }

    // MARK: Navigation

    func isLocal(_ url: URL) -> Bool {
        if ["about", "blob", "data"].contains(url.scheme ?? "") { return true }
        return (url.host == "127.0.0.1" || url.host == "localhost") && (url.port ?? 80) == config.port
    }

    /// Streaming sites where you watch games. They open in Google Chrome when it's installed: Safari blanks protected
    /// video in screen captures, which would keep Pivot from reading the game clock off your screen.
    static let watchHosts: Set<String> = [
        "tv.youtube.com", "www.youtube.com", "youtube.com", "play.hbomax.com", "www.fubo.tv", "www.paramountplus.com",
        "www.peacocktv.com", "plus.espn.com",
    ]
    static let chromeBundle = "com.google.Chrome"

    /// Settings → Watch in Chrome (``watch_browser`` in app-settings.json): on or off, and the profile to open.
    func chromeChoice() -> (enabled: Bool, profile: String?) {
        let file = config.repo.appendingPathComponent(".local/app-settings.json")
        guard let data = try? Data(contentsOf: file),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let raw = json["watch_browser"] as? [String: Any] else { return (true, nil) }
        var profile = raw["profile"] as? String
        // Only a plain profile folder name ever reaches Chrome's command line.
        if let name = profile, name.isEmpty || name.count > 64 || name.range(of: "^[A-Za-z0-9 _-]+$", options: .regularExpression) == nil {
            profile = nil
        }
        return (raw["chrome"] as? Bool ?? true, profile)
    }

    /// Links off the site open in the default browser, except streaming sites, which open in Chrome in the chosen
    /// profile (so you're signed in to YouTube TV, not dropped into Guest).
    func openExternal(_ url: URL) {
        let choice = chromeChoice()
        guard choice.enabled, url.scheme == "https", let host = url.host?.lowercased(), Self.watchHosts.contains(host),
              let chrome = NSWorkspace.shared.urlForApplication(withBundleIdentifier: Self.chromeBundle) else {
            NSWorkspace.shared.open(url)
            return
        }
        let configuration = NSWorkspace.OpenConfiguration()
        configuration.activates = true
        let fallback: @Sendable (Error?) -> Void = { error in
            if error != nil { Task { @MainActor in NSWorkspace.shared.open(url) } }
        }
        guard let profile = choice.profile else {
            NSWorkspace.shared.open([url], withApplicationAt: chrome, configuration: configuration) { _, error in fallback(error) }
            return
        }
        // A new Chrome process with the profile flag hands the link to the running Chrome (like `open -na`).
        configuration.createsNewApplicationInstance = true
        configuration.arguments = ["--profile-directory=\(profile)", url.absoluteString]
        NSWorkspace.shared.openApplication(at: chrome, configuration: configuration) { _, error in fallback(error) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if action.shouldPerformDownload { return decisionHandler(.download) }
        if isLocal(url) || action.targetFrame?.isMainFrame == false { return decisionHandler(.allow) }
        openExternal(url)
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping @MainActor (WKNavigationResponsePolicy) -> Void) {
        let disposition = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        if disposition.lowercased().hasPrefix("attachment") || !response.canShowMIMEType {
            return decisionHandler(.download)
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        guard webView === self.webView else { return }  // Pivot's panel just shows its own loading state.
        // The API is restarting (e.g. after an update): wait for it, then return to the same page.
        let nsError = error as NSError
        guard showingSite, nsError.domain == NSURLErrorDomain,
              [NSURLErrorCannotConnectToHost, NSURLErrorNetworkConnectionLost, NSURLErrorTimedOut].contains(nsError.code) else { return }
        let target = (nsError.userInfo[NSURLErrorFailingURLErrorKey] as? URL) ?? webView.url
        showingSite = false
        // The splash keeps its restart message: the log here is the old run's, so it is not tailed for stages.
        showSplash(message: "Restarting to finish an update")
        Task {
            if await server.waitUntilReady() {
                _ = try? await webView.evaluateJavaScript("window.finish && finish()")
                try? await Task.sleep(nanoseconds: 480_000_000)
                showingSite = true
                webView.load(URLRequest(url: target ?? config.base))
            } else {
                serverExited(nil)
            }
        }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.reload() }

    // MARK: Downloads

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping @MainActor (URL?) -> Void) {
        let folder = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
        let name = (suggestedFilename as NSString).deletingPathExtension
        let ext = (suggestedFilename as NSString).pathExtension
        var destination = folder.appendingPathComponent(suggestedFilename)
        var counter = 2
        while FileManager.default.fileExists(atPath: destination.path) {
            destination = folder.appendingPathComponent(ext.isEmpty ? "\(name) \(counter)" : "\(name) \(counter).\(ext)")
            counter += 1
        }
        downloads[ObjectIdentifier(download)] = destination
        completionHandler(destination)
    }

    func downloadDidFinish(_ download: WKDownload) {
        if let url = downloads.removeValue(forKey: ObjectIdentifier(download)) {
            NSWorkspace.shared.activateFileViewerSelecting([url])
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        downloads.removeValue(forKey: ObjectIdentifier(download))
        let alert = NSAlert(error: error)
        alert.beginSheetModal(for: window)
    }

    // MARK: Page UI

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url {
            if isLocal(url) { webView.load(action.request) } else { openExternal(url) }
        }
        return nil
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor (String?) -> Void) {
        let alert = NSAlert()
        alert.messageText = prompt
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24))
        field.stringValue = defaultText ?? ""
        alert.accessoryView = field
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn ? field.stringValue : nil) }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.urls : nil) }
    }
}

// MARK: - Notifications

/// Game alerts on this Mac, even with Courtside closed. A launchd agent (~/Library/LaunchAgents/local.courtside.notifier.plist)
/// runs this app with --notify every minute; each run reads ESPN's scoreboard, decides which alerts are new, posts them
/// through Notification Center, and records them so each fires once per game.
///
/// Alerts (each switchable in Settings, saved in .local/app-settings.json under "notifications"):
/// - Upset alert: a ranked team trails a worse-ranked or unranked one by 3+ with 10:00 or less in the 2nd half or in OT.
///   Upset final: it lost. Upsets always involve a ranked team, so they ignore the scope setting.
/// - Close game: within 5 points in the last 3:00 of the 2nd half; and when a game goes to overtime.
/// - Final score: games in scope ("ranked_watchlist": a ranked team or a watchlist game; "watchlist"; "all").
/// Finals are only sent for games this notifier saw before they ended, so turning alerts on never floods old results.
enum Notifier {
    static let label = "local.courtside.notifier"
    static var agentURL: URL { FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/LaunchAgents/\(label).plist") }
    static var stateURL: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Courtside/notifier-state.json")
    }
    static let scoreboard = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard"

    struct Settings { var enabled = false, upsets = true, close = true, finals = true, scope = "ranked_watchlist" }

    static func settings(config: Config) -> Settings? {
        let url = config.repo.appendingPathComponent(".local/app-settings.json")
        guard let data = try? Data(contentsOf: url),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        let raw = json["notifications"] as? [String: Any] ?? [:]
        var s = Settings()
        s.enabled = raw["enabled"] as? Bool ?? false
        s.upsets = raw["upsets"] as? Bool ?? true
        s.close = raw["close"] as? Bool ?? true
        s.finals = raw["finals"] as? Bool ?? true
        s.scope = raw["scope"] as? String ?? "ranked_watchlist"
        return s
    }

    // MARK: launchd agent

    static func installAgent() {
        guard let executable = Bundle.main.executablePath else { return }
        let logs = logDirectory.path
        let plist: [String: Any] = [
            "Label": label, "ProgramArguments": [executable, "--notify"], "StartInterval": 60, "RunAtLoad": true,
            "LowPriorityIO": true, "StandardOutPath": "\(logs)/notifier.log", "StandardErrorPath": "\(logs)/notifier.log",
        ]
        try? FileManager.default.createDirectory(at: logDirectory, withIntermediateDirectories: true)
        try? FileManager.default.createDirectory(at: agentURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        let existing = (try? Data(contentsOf: agentURL)).flatMap { try? PropertyListSerialization.propertyList(from: $0, format: nil) as? NSDictionary }
        let loaded = launchctl(["print", "gui/\(getuid())/\(label)"]) == 0
        if existing == (plist as NSDictionary), loaded { return }
        guard let data = try? PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0) else { return }
        try? data.write(to: agentURL)
        _ = launchctl(["bootout", "gui/\(getuid())/\(label)"])
        _ = launchctl(["bootstrap", "gui/\(getuid())", agentURL.path])
    }

    static func removeAgent() {
        _ = launchctl(["bootout", "gui/\(getuid())/\(label)"])
        try? FileManager.default.removeItem(at: agentURL)
    }

    static func agentInstalled() -> Bool { FileManager.default.fileExists(atPath: agentURL.path) }

    @discardableResult
    static func launchctl(_ arguments: [String]) -> Int32 {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        process.arguments = arguments
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        do { try process.run() } catch { return -1 }
        process.waitUntilExit()
        return process.terminationStatus
    }

    static func post(id: String, title: String, subtitle: String, body: String, thread: String, path: String = "/today",
                     completion: @escaping (Error?) -> Void) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.subtitle = subtitle
        content.body = body
        content.sound = .default
        content.threadIdentifier = thread
        content.userInfo = ["path": path]
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: id, content: content, trigger: nil), withCompletionHandler: completion)
    }

    // MARK: One pass

    struct Side { let name: String; let names: [String]; let rank: Int?; let score: Int }
    struct Game { let id: String; let away: Side; let home: Side; let state: String; let period: Int; let clock: Double; let detail: String; let date: String }

    /// `dryRun` (--notify --dry-run) prints what would be sent, as if every game had been seen in progress, and
    /// changes nothing: no permission needed, no state saved.
    static func run(config: Config, dryRun: Bool = false) {
        guard var settings = settings(config: config) ?? (dryRun ? Settings() : nil) else { return }
        if dryRun { settings.enabled = true }
        guard settings.enabled else { return }
        if !dryRun {
            let authorized = DispatchSemaphore(value: 0)
            var allowed = false
            UNUserNotificationCenter.current().getNotificationSettings { s in allowed = [.authorized, .provisional].contains(s.authorizationStatus); authorized.signal() }
            authorized.wait()
            guard allowed else { return }
        }

        var eastern = Calendar(identifier: .gregorian)
        eastern.timeZone = TimeZone(identifier: "America/New_York")!
        let now = Date()
        let format = DateFormatter()
        format.timeZone = eastern.timeZone
        format.dateFormat = "yyyyMMdd"
        var dates = [format.string(from: now)]
        if eastern.component(.hour, from: now) < 4, let yesterday = eastern.date(byAdding: .day, value: -1, to: now) {
            dates.insert(format.string(from: yesterday), at: 0)   // late West Coast games end after midnight Eastern
        }
        let games = dates.flatMap { fetch(date: $0) }
        guard !games.isEmpty else { return }
        let watch = watchlist(config: config)

        // State: each game's last seen state and the alerts already sent. A first run only records.
        var state = (try? Data(contentsOf: stateURL)).flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: [String: Any]] }
        let firstRun = state == nil && !dryRun
        var games_state = state ?? [:]
        var outgoing: [(id: String, title: String, subtitle: String, body: String)] = []

        for game in games {
            var record = games_state[game.id] ?? ["sent": [String](), "date": game.date]
            var sent = Set(record["sent"] as? [String] ?? [])
            let lastState = record["state"] as? String ?? (dryRun ? "in" : nil)
            func send(_ kind: String, _ title: String, _ body: String) {
                guard !sent.contains(kind) else { return }
                sent.insert(kind)
                if !firstRun { outgoing.append((id: "\(game.id)-\(kind)", title: title, subtitle: line(game), body: body)) }
            }
            let ranked = game.away.rank != nil || game.home.rank != nil
            let watched = watch.contains { pair in matches(pair, game) }
            let inScope = settings.scope == "all" || watched || (settings.scope == "ranked_watchlist" && ranked)
            // The favorite is the better-ranked team; an upset needs it ranked and the other team worse or unranked.
            let (favorite, underdog) = (game.away.rank ?? 99) < (game.home.rank ?? 99) ? (game.away, game.home) : (game.home, game.away)
            let upsetPossible = favorite.rank != nil && (underdog.rank ?? 99) > favorite.rank!
            let late = game.period > 2 || (game.period == 2 && game.clock <= 600)
            let crunch = game.period > 2 || (game.period == 2 && game.clock <= 180)

            if game.state == "in" {
                if settings.upsets, upsetPossible, late, underdog.score - favorite.score >= 3 {
                    send("upset_alert", "Upset alert", "\(label(favorite)) trails · \(game.detail)")
                }
                if settings.close, inScope || upsetPossible {
                    if crunch, game.period == 2, abs(game.away.score - game.home.score) <= 5 { send("close", "Close game", game.detail) }
                    if game.period > 2 { send("overtime", "Overtime", "Tied at the end of regulation · \(game.detail)") }
                }
            } else if game.state == "post", let last = lastState, last != "post" {
                if settings.upsets, upsetPossible, underdog.score > favorite.score {
                    send("upset_final", "Upset final", game.detail)
                } else if settings.finals, inScope {
                    send("final", "Final", game.detail)
                }
            }
            record["state"] = game.state
            record["sent"] = Array(sent)
            games_state[game.id] = record
        }
        // Forget games more than three days old.
        let cutoff = format.string(from: eastern.date(byAdding: .day, value: -3, to: now)!)
        games_state = games_state.filter { ($0.value["date"] as? String ?? "") >= cutoff }
        if dryRun {
            print("\(games.count) games, \(watch.count) watchlist games")
            outgoing.forEach { print("\($0.title): \($0.subtitle) · \($0.body)") }
            return
        }
        state = games_state
        try? FileManager.default.createDirectory(at: stateURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        if let data = try? JSONSerialization.data(withJSONObject: state!) { try? data.write(to: stateURL, options: .atomic) }

        let group = DispatchGroup()
        for alert in outgoing {
            group.enter()
            post(id: alert.id, title: alert.title, subtitle: alert.subtitle, body: alert.body, thread: alert.id.components(separatedBy: "-").first ?? alert.id) { error in
                if let error { print("Courtside notifier: \(error.localizedDescription)") }
                group.leave()
            }
        }
        _ = group.wait(timeout: .now() + 10)
    }

    static func label(_ side: Side) -> String { side.rank.map { "No. \($0) \(side.name)" } ?? side.name }

    /// "Clemson 61, No. 5 Duke 55": the leader first.
    static func line(_ game: Game) -> String {
        let (first, second) = game.away.score >= game.home.score ? (game.away, game.home) : (game.home, game.away)
        return "\(label(first)) \(first.score), \(label(second)) \(second.score)"
    }

    static func fetch(date: String) -> [Game] {
        guard let url = URL(string: "\(scoreboard)?dates=\(date)&groups=50&limit=500") else { return [] }
        var request = URLRequest(url: url, timeoutInterval: 20)
        request.setValue("Courtside/1.0", forHTTPHeaderField: "User-Agent")
        let done = DispatchSemaphore(value: 0)
        var payload: Data?
        URLSession.shared.dataTask(with: request) { data, response, _ in
            if (response as? HTTPURLResponse)?.statusCode == 200 { payload = data }
            done.signal()
        }.resume()
        _ = done.wait(timeout: .now() + 25)
        guard let payload, let json = try? JSONSerialization.jsonObject(with: payload) as? [String: Any],
              let events = json["events"] as? [[String: Any]] else { return [] }
        return events.compactMap { event in
            guard let id = event["id"] as? String,
                  let competition = (event["competitions"] as? [[String: Any]])?.first,
                  let competitors = competition["competitors"] as? [[String: Any]],
                  let status = competition["status"] as? [String: Any] ?? event["status"] as? [String: Any],
                  let type = status["type"] as? [String: Any] else { return nil }
            func side(_ where_: String) -> Side? {
                guard let c = competitors.first(where: { $0["homeAway"] as? String == where_ }),
                      let team = c["team"] as? [String: Any] else { return nil }
                let rank = (c["curatedRank"] as? [String: Any])?["current"] as? Int
                let name = team["location"] as? String ?? team["shortDisplayName"] as? String ?? "Team"
                let names = ["location", "shortDisplayName", "displayName", "name"].compactMap { team[$0] as? String }
                return Side(name: name, names: names, rank: rank.flatMap { (1...25).contains($0) ? $0 : nil },
                            score: Int(c["score"] as? String ?? "") ?? 0)
            }
            guard let away = side("away"), let home = side("home") else { return nil }
            return Game(id: id, away: away, home: home, state: type["state"] as? String ?? "pre",
                        period: status["period"] as? Int ?? 0, clock: status["clock"] as? Double ?? 0,
                        detail: type["shortDetail"] as? String ?? type["detail"] as? String ?? "", date: date)
        }
    }

    // MARK: Watchlists (read straight from the local personal database)

    static func normalize(_ name: String) -> String {
        var s = name.lowercased()
        if let paren = s.range(of: "(") { s = String(s[..<paren.lowerBound]) }
        s = s.replacingOccurrences(of: "&", with: " and ").replacingOccurrences(of: "'", with: "").replacingOccurrences(of: ".", with: "")
        s = s.replacingOccurrences(of: "saint ", with: "st ").replacingOccurrences(of: "state", with: "st")
        return s.components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }.joined(separator: " ")
    }

    static func watchlist(config: Config) -> [(String, String)] {
        let path = config.repo.appendingPathComponent(".local/personal.sqlite").path
        var db: OpaquePointer?
        guard sqlite3_open_v2(path, &db, SQLITE_OPEN_READONLY, nil) == SQLITE_OK else { return [] }
        defer { sqlite3_close(db) }
        var statement: OpaquePointer?
        let sql = "SELECT away_team, home_team FROM watch_list_items WHERE game_date >= date('now', '-2 day')"
        guard sqlite3_prepare_v2(db, sql, -1, &statement, nil) == SQLITE_OK else { return [] }
        defer { sqlite3_finalize(statement) }
        var pairs: [(String, String)] = []
        while sqlite3_step(statement) == SQLITE_ROW {
            guard let a = sqlite3_column_text(statement, 0), let b = sqlite3_column_text(statement, 1) else { continue }
            pairs.append((normalize(String(cString: a)), normalize(String(cString: b))))
        }
        return pairs
    }

    static func matches(_ pair: (String, String), _ game: Game) -> Bool {
        let away = Set(game.away.names.map(normalize)), home = Set(game.home.names.map(normalize))
        return (away.contains(pair.0) && home.contains(pair.1)) || (away.contains(pair.1) && home.contains(pair.0))
    }
}

// The background notifier (run by launchd every minute): one pass over the scoreboard, then exit. No window, no Dock icon.
if CommandLine.arguments.contains("--notify") {
    Notifier.run(config: Config.load(), dryRun: CommandLine.arguments.contains("--dry-run"))
    exit(0)
}

let app = NSApplication.shared
let delegate = MainActor.assumeIsolated { AppDelegate() }
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
