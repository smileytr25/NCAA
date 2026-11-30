package app.courtside.pivot;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.WebSettings;
import android.webkit.WebView;

/**
 * Courtside as a TV app: the whole site full screen, opened from the TV's apps row and driven with the remote.
 *
 * Pages come from the Mac when it's on (its Courtside through the ADB tunnel the Mac keeps open: everything, Watch
 * with Pivot included), else from the cloud server the Mac set up (everything but Pivot). See Servers. With neither
 * reachable it shows a waiting screen and tries again on its own.
 *
 * While open, it also takes pages the phone sends (RemotePoller), and the Mac can open one directly:
 *   am start -n app.courtside.pivot/.CourtsideActivity --es path /games/…
 *
 * The page sees "CourtsideTV" in the user agent and turns on remote navigation: the arrows move between controls,
 * OK presses one. Back goes back a page, and leaves the app from the first one.
 */
public class CourtsideActivity extends Activity implements Runnable {
    private static final long RETRY_MS = 4000;
    private static final String SPLASH = "file:///android_asset/splash.html";
    // The whole intro builds in over about 2.4 seconds (the wordmark, then the tagline and progress line); it then
    // holds a moment. The Mac app's minimum is shorter because its server always takes longer than that to start.
    private static final long SPLASH_MIN_MS = 3200;
    private static final long SPLASH_FADE_MS = 480;
    private boolean splashUp;      // The launch screen was asked for and hasn't been replaced yet.
    private long splashShownAt;   // When it finished loading (the intro runs from there); 0 until then.
    private String splashTarget;  // The page to open once the intro has run, when chosen before it finished loading.
    private boolean clearHistory;  // The next real page drops the launch/waiting screens from Back.
    private final Handler handler = new Handler(Looper.getMainLooper());
    private WebView web;
    private boolean waiting;
    private String base;
    private String pendingPath;
    private volatile String path = "/";
    private RemotePoller remote;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        // The launch screen's own black from the first frame (the web engine takes a moment to start on a TV).
        getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.rgb(10, 10, 12)));
        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(10, 10, 12));
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setUserAgentString(settings.getUserAgentString() + " CourtsideTV/1");
        web.setWebViewClient(new TvPageClient(this));
        web.addJavascriptInterface(new MacBridge(this, web), "CourtsideNative");
        web.setFocusable(true);
        web.setFocusableInTouchMode(true);
        setContentView(web);
        web.requestFocus(View.FOCUS_DOWN);
        takeIntent(getIntent());
        if (state != null && state.getString("base") != null) {
            base = state.getString("base");
            web.restoreState(state);
        } else {
            // The same launch screen as the Mac app, while the TV finds the Mac (or the site).
            splashUp = true;
            clearHistory = true;
            web.loadUrl(SPLASH);
            choose();
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        takeIntent(intent);
        if (pendingPath != null && base != null) openPath(pendingPath);
    }

    /** The Mac's set-up (cloud server and key) and a page to open, from the launching intent. */
    private void takeIntent(Intent intent) {
        if (intent == null) return;
        String cloud = intent.getStringExtra("cloud");
        if (cloud != null) Servers.save(this, cloud, intent.getStringExtra("key"));
        Servers.saveMac(this, intent.getStringExtra("mac"));
        String wanted = intent.getStringExtra("path");
        if (wanted != null && wanted.startsWith("/") && !wanted.startsWith("//")) pendingPath = wanted;
    }

    /** Pick the Mac or the cloud (off the main thread), then load. */
    private void choose() {
        String cloud = Servers.cloud(this);
        if (cloud != null && !Servers.key(this).isEmpty()) {  // A cloud server's key (the static site has none).
            CookieManager cookies = CookieManager.getInstance();
            cookies.setAcceptCookie(true);
            cookies.setCookie(cloud, "courtside_key=" + Servers.key(this) + "; Path=/; Secure; HttpOnly");
            cookies.flush();
        }
        new ServerProbe(this, cloud).start();
    }

    void serverChosen(String chosen) {
        base = chosen;
        String target = base + (pendingPath != null ? pendingPath : "/");
        pendingPath = null;
        if (!splashUp) {
            load(target);
            return;
        }
        splashTarget = target;
        if (splashShownAt != 0) finishSplashSoon();  // Otherwise once the launch screen has loaded (loaded()).
    }

    /** Let the intro run its course (as the Mac app does), then fade it out and open ``splashTarget``. */
    private void finishSplashSoon() {
        splashSay(Servers.LOCAL.equals(base) ? "Connecting to your Mac" : "Loading today’s games");
        long wait = Math.max(0, SPLASH_MIN_MS - (System.currentTimeMillis() - splashShownAt));
        handler.postDelayed(new SplashStep(this, SplashStep.FINISH, splashTarget), wait);
        splashTarget = null;
    }

    void splashSay(String text) {
        if (splashUp && splashShownAt != 0) web.evaluateJavascript("window.say && say(" + org.json.JSONObject.quote(text) + ")", null);
    }

    void splashFinish(String target) {
        web.evaluateJavascript("window.finish && finish()", null);
        handler.postDelayed(new SplashStep(this, SplashStep.LOAD, target), SPLASH_FADE_MS);
    }

    void load(String target) {
        splashUp = false;
        splashShownAt = 0;
        web.loadUrl(target);
    }

    /** Open a page of the current server (from the phone, or the Mac). */
    void openPath(String wanted) {
        if (wanted == null || !wanted.startsWith("/") || wanted.startsWith("//") || base == null) return;
        web.loadUrl(base + wanted);
    }

    String currentPath() {
        return path;
    }

    /** Retry (posted while waiting): the Mac or the cloud may be back. */
    @Override
    public void run() {
        choose();
    }

    void loaded(String url) {
        if (SPLASH.equals(url) && splashUp && splashShownAt == 0) {
            splashShownAt = System.currentTimeMillis();  // On screen now: the intro's clock starts here.
            if (splashTarget != null) finishSplashSoon();
            else splashSay("Finding your Mac");
            return;
        }
        if (url == null || !url.startsWith("http")) return;
        waiting = false;
        if (clearHistory) {  // Back shouldn't return to the launch or waiting screen.
            web.clearHistory();
            clearHistory = false;
        }
        Uri uri = Uri.parse(url);
        path = uri.getEncodedPath() == null ? "/" : uri.getEncodedPath() + (uri.getEncodedQuery() != null ? "?" + uri.getEncodedQuery() : "");
    }

    void showWaiting() {
        waiting = true;
        splashUp = false;
        splashShownAt = 0;
        clearHistory = true;
        web.loadDataWithBaseURL(null, Servers.cloud(this) != null ? WAITING_ANY : WAITING_MAC, "text/html", "utf-8", null);
        handler.removeCallbacks(this);
        handler.postDelayed(this, RETRY_MS);
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && !waiting && web.canGoBack()) {
            web.goBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        String cloud = Servers.cloud(this);
        // The phone's remote goes through a cloud server; the static site has nowhere to keep it.
        if (cloud != null && !Servers.key(this).isEmpty() && remote == null) {
            remote = new RemotePoller(this, cloud, Servers.key(this));
            remote.start();
        }
        if (waiting) {
            handler.removeCallbacks(this);
            handler.post(this);
        }
    }

    @Override
    protected void onPause() {
        web.onPause();
        handler.removeCallbacks(this);
        if (remote != null) {
            remote.finish();
            remote = null;
        }
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("base", base);
        web.saveState(state);
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(this);
        web.destroy();
        super.onDestroy();
    }

    private static final String PAGE = "<!doctype html><meta name=viewport content='width=device-width'>"
            + "<body style='margin:0;height:100vh;display:flex;align-items:center;justify-content:center;"
            + "background:#0b0b0d;color:#e2e8f0;font-family:sans-serif;text-align:center'><div>"
            + "<div style='width:72px;height:72px;margin:0 auto 28px;border-radius:50%;background:#ff8a3d'></div>";
    private static final String WAITING_MAC = PAGE
            + "<h1 style='font-size:32px;font-weight:600;margin:0'>Waiting for Courtside on your Mac</h1>"
            + "<p style='font-size:18px;color:#94a3b8;margin:14px 0 0'>Open Courtside on the Mac, on the same Wi-Fi as this TV.<br>"
            + "This screen connects by itself as soon as it can.</p></div>";
    private static final String WAITING_ANY = PAGE
            + "<h1 style='font-size:32px;font-weight:600;margin:0'>Can’t reach Courtside</h1>"
            + "<p style='font-size:18px;color:#94a3b8;margin:14px 0 0'>Check that this TV is online.<br>"
            + "This screen connects by itself as soon as it can.</p></div>";
}
