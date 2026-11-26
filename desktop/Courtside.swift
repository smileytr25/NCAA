// Courtside for macOS: starts the local API (python -m utility.desktop serve) and shows the site.
//
// Built by desktop/build.sh, which records the repository path in Info.plist.

import Cocoa
import WebKit

struct Config {
    let repo: URL
    let python: String
    let port: Int
    let extraPath: String

    static func load() -> Config {
        let info = Bundle.main.infoDictionary ?? [:]
        let env = ProcessInfo.processInfo.environment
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
        // Apps launched from Finder get a minimal PATH; git, npm and node live elsewhere.
        let paths = [config.extraPath, "/opt/homebrew/bin", "/usr/local/bin", env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin"]
        env["PATH"] = paths.filter { !$0.isEmpty }.joined(separator: ":")
        env["PYTHONUNBUFFERED"] = "1"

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
        MainActor.assumeIsolated { target?.handle(action: action) }
    }
}

// MARK: - App

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    let config = Config.load()
    lazy var server = Server(config: config)
    var window: NSWindow!
    var webView: WKWebView!
    var showingSite = false
    var pendingURL: URL?
    var tailTimer: Timer?
    var downloads: [ObjectIdentifier: URL] = [:]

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

        webView = WKWebView(frame: .zero, configuration: configuration)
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
        window.contentView = webView
        window.center()
        window.setFrameAutosaveName("CourtsideMain")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        server.onExit = { [weak self] status in self?.serverExited(status) }
        launch()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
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

    /// The branded launch screen: the Courtside ball draws in over faint court lines, the wordmark rises, and a slim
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
        .court { position: fixed; inset: 0; width: 100%; height: 100%; opacity: 0; animation: fade 1.6s .2s var(--ease) forwards;
                 -webkit-mask-image: radial-gradient(ellipse 34% 42% at 50% 50%, transparent 35%, #000 100%); }
        .court path, .court circle, .court line { fill: none; stroke: rgb(255 255 255 / .055); stroke-width: 1.5; vector-effect: non-scaling-stroke;
                     stroke-dasharray: 3000; stroke-dashoffset: 3000; animation: draw 2.4s .25s var(--ease) forwards; }
        .glow { position: fixed; left: 50%; top: 46%; width: 620px; height: 620px; margin: -310px 0 0 -310px; border-radius: 50%;
                background: radial-gradient(circle, rgb(255 138 61 / .20), rgb(255 138 61 / .05) 42%, transparent 68%);
                opacity: 0; transform: scale(.7); animation: glow-in 1.4s var(--ease) forwards, breathe 4.2s 1.4s ease-in-out infinite; }
        main { position: relative; display: flex; flex-direction: column; align-items: center; transition: opacity .42s ease, transform .42s var(--ease), filter .42s ease; }
        main.out { opacity: 0; transform: scale(1.04); filter: blur(6px); }
        .mark { position: relative; width: 108px; height: 108px; margin-bottom: 30px; }
        .float { animation: float 3.2s 1.5s ease-in-out infinite; }
        .ball { width: 108px; height: 108px; display: block; opacity: 0; transform: scale(.55); filter: blur(8px);
                animation: pop .9s .05s var(--ease) forwards; }
        .spin { transform-origin: 60px 60px; animation: spin 14s 1.4s linear infinite; }
        .seam { fill: none; stroke: #141417; stroke-width: 4.2; stroke-linecap: round; stroke-dasharray: 200; stroke-dashoffset: 200;
                animation: draw 1s var(--ease) forwards; }
        .seam:nth-of-type(1) { animation-delay: .45s } .seam:nth-of-type(2) { animation-delay: .55s }
        .seam:nth-of-type(3) { animation-delay: .65s } .seam:nth-of-type(4) { animation-delay: .75s }
        .shadow { position: absolute; left: 50%; bottom: -22px; width: 70px; height: 10px; margin-left: -35px; border-radius: 50%;
                  background: radial-gradient(rgb(0 0 0 / .55), transparent 70%); opacity: 0; animation: fade .8s .5s forwards, shadow 3.2s 1.5s ease-in-out infinite; }
        h1 { margin: 0; font-size: 40px; font-weight: 650; letter-spacing: -0.035em; line-height: 1; display: flex; overflow: hidden; padding-bottom: 4px; }
        h1 span { display: inline-block; opacity: 0; transform: translateY(105%); animation: rise .8s calc(.75s + var(--i) * 45ms) var(--ease) forwards; }
        .tag { margin: 12px 0 0; font-size: 12px; font-weight: 600; letter-spacing: .22em; text-transform: uppercase; color: rgb(255 255 255 / .38);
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
        @keyframes draw { to { stroke-dashoffset: 0; } }
        @keyframes fade { to { opacity: 1; } }
        @keyframes pop { to { opacity: 1; transform: scale(1); filter: blur(0); } }
        @keyframes rise { to { opacity: 1; transform: translateY(0); } }
        @keyframes spin { to { transform: rotate(360deg); } }
        @keyframes float { 50% { transform: translateY(-7px); } }
        @keyframes shadow { 50% { transform: scale(.78); opacity: .55; } }
        @keyframes glow-in { to { opacity: 1; transform: scale(1); } }
        @keyframes breathe { 50% { transform: scale(1.08); opacity: .8; } }
        @keyframes sweep { from { transform: translateX(-110%); } to { transform: translateX(250%); } }
        @media (prefers-reduced-motion: reduce) {
          *, *::before, *::after { animation-duration: .01ms !important; animation-delay: 0s !important; animation-iteration-count: 1 !important; }
          .progress::after { left: 29%; }
        }
        </style></head><body>
        <svg class="court" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <line x1="0" y1="450" x2="1440" y2="450"/><circle cx="720" cy="450" r="120"/><circle cx="720" cy="450" r="36"/>
          <path d="M0 210 H190 V690 H0"/><path d="M190 330 A120 120 0 0 1 190 570"/><path d="M0 70 H90 A380 380 0 0 1 90 830 H0"/>
          <path d="M1440 210 H1250 V690 H1440"/><path d="M1250 330 A120 120 0 0 0 1250 570"/><path d="M1440 70 H1350 A380 380 0 0 0 1350 830 H1440"/>
        </svg>
        <div class="glow"></div>
        <main id="main">
          <div class="mark"><div class="float">
            <svg class="ball" viewBox="0 0 120 120" aria-hidden="true">
              <defs><clipPath id="clip"><circle cx="60" cy="60" r="50"/></clipPath>
                <radialGradient id="shade" cx="38%" cy="32%" r="75%"><stop offset="0" stop-color="#ffb07a"/><stop offset=".55" stop-color="#ff8a3d"/><stop offset="1" stop-color="#e0661f"/></radialGradient></defs>
              <g class="spin"><circle cx="60" cy="60" r="50" fill="url(#shade)"/>
                <g clip-path="url(#clip)">
                  <path class="seam" d="M60 10 V110"/><path class="seam" d="M10 60 H110"/>
                  <path class="seam" d="M-22.7 2.3 A57.7 57.7 0 0 1 -22.7 117.7"/><path class="seam" d="M142.7 2.3 A57.7 57.7 0 0 0 142.7 117.7"/>
                </g></g>
            </svg></div><div class="shadow"></div></div>
          <h1 aria-label="Courtside">\(letters)</h1>
          <p class="tag">College basketball, studied</p>
          <div class="progress" role="progressbar" aria-label="Starting Courtside"></div>
          <div class="stage" aria-live="polite"><span id="stage">Warming up</span></div>
        </main>
        <p class="hint" id="hint">The first launch builds everything and can take a minute or two.</p>
        <script>
        // Plain-language stages, matched against the startup log (latest stage wins; it never goes backwards).
        const stages = [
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
          if (reached >= 0 && reached <= 2) document.getElementById("hint").classList.add("show");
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

    func handle(action: String) {
        switch action {
        case "retry": server.stop(); launch()
        case "openLog": NSWorkspace.shared.open(logFile)
        case "print": printPage()
        default: break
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

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if action.shouldPerformDownload { return decisionHandler(.download) }
        if isLocal(url) || action.targetFrame?.isMainFrame == false { return decisionHandler(.allow) }
        NSWorkspace.shared.open(url)  // Links off the site open in the default browser.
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
            if isLocal(url) { webView.load(action.request) } else { NSWorkspace.shared.open(url) }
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

let app = NSApplication.shared
let delegate = MainActor.assumeIsolated { AppDelegate() }
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
