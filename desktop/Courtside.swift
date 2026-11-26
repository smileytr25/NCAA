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

    func launch(target: URL? = nil) {
        showingSite = false
        showStatus(title: "Starting Courtside", detail: "Checking for changes and starting the local API. The first launch builds the site and can take a minute or two.")
        startTail()
        Task {
            do {
                try await server.start()
                if await server.waitUntilReady() {
                    stopTail()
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
        tailTimer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.setLog(logTail(lines: 6)) }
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
        showStatus(title: "Restarting Courtside", detail: "The local API is restarting, usually to finish an update.")
        startTail()
        Task {
            if await server.waitUntilReady() {
                stopTail()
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
