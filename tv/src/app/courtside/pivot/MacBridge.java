package app.courtside.pivot;

import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONObject;

import java.util.regex.Pattern;

/**
 * What the TV app's page can ask of the TV app itself (``window.CourtsideNative``), whichever server it came from.
 *
 * - ``notebook()``: March Lab's saved games, as last copied from the Mac (Servers.saveNotebook), so they're here even
 *   while the Mac is off.
 * - ``checkMac(callback)``: is Courtside on the Mac connected? If not, is the Mac on the network at all? Answers
 *   "connected", "closed" (the Mac answers but Courtside isn't running), "off" (no answer from the Mac), or
 *   "unknown" (the Mac's address was never given to the TV).
 * - ``watch(body, callback)`` and ``watchStatus(callback)``: Watch with Pivot, through the Mac (POST/GET
 *   /api/tv/watch over the tunnel), for pages that came from the static site.
 *
 * Callbacks are the names of page functions, called with one JSON string; network work runs off the main thread.
 */
final class MacBridge {
    private static final Pattern CALLBACK = Pattern.compile("^[A-Za-z_$][\\w$.]{0,80}$");
    private final CourtsideActivity activity;
    private final WebView web;

    MacBridge(CourtsideActivity activity, WebView web) {
        this.activity = activity;
        this.web = web;
    }

    @JavascriptInterface
    public String notebook() {
        return Servers.notebook(activity);
    }

    @JavascriptInterface
    public void checkMac(String callback) {
        if (!CALLBACK.matcher(String.valueOf(callback)).matches()) return;
        new Worker(this, "check", null, callback).start();
    }

    @JavascriptInterface
    public void watch(String body, String callback) {
        if (!CALLBACK.matcher(String.valueOf(callback)).matches() || body == null || body.length() > 4000) return;
        new Worker(this, "watch", body, callback).start();
    }

    @JavascriptInterface
    public void watchStatus(String callback) {
        if (!CALLBACK.matcher(String.valueOf(callback)).matches()) return;
        new Worker(this, "status", null, callback).start();
    }

    /** "connected", "closed", "off", or "unknown"; copies the notebook while the Mac is connected. */
    String macState() {
        if (Servers.localUp()) {
            Servers.copyNotebook(activity);
            return "connected";
        }
        String mac = Servers.macAddress(activity);
        if (mac == null) return "unknown";
        return Servers.hostAwake(mac) ? "closed" : "off";
    }

    void reply(String callback, String json) {
        String script = callback + "(" + JSONObject.quote(json) + ")";
        activity.runOnUiThread(new Script(web, script));
    }

    static final class Worker extends Thread {
        private final MacBridge bridge;
        private final String kind, body, callback;

        Worker(MacBridge bridge, String kind, String body, String callback) {
            super("courtside-bridge");
            this.bridge = bridge;
            this.kind = kind;
            this.body = body;
            this.callback = callback;
            setDaemon(true);
        }

        @Override
        public void run() {
            String result;
            try {
                if ("check".equals(kind)) {
                    result = new JSONObject().put("state", bridge.macState()).toString();
                } else if ("watch".equals(kind)) {
                    result = Servers.send("POST", Servers.LOCAL + "/api/tv/watch", body, 15000);
                } else {
                    result = Servers.send("GET", Servers.LOCAL + "/api/tv/watch", null, 8000);
                }
            } catch (Exception error) {
                result = "{\"error\":\"The TV couldn’t reach your Mac\"}";
            }
            bridge.reply(callback, result == null ? "{\"error\":\"The TV couldn’t reach your Mac\"}" : result);
        }
    }

    static final class Script implements Runnable {
        private final WebView web;
        private final String script;

        Script(WebView web, String script) {
            this.web = web;
            this.script = script;
        }

        @Override
        public void run() {
            web.evaluateJavascript(script, null);
        }
    }
}
