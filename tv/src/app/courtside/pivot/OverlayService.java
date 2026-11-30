package app.courtside.pivot;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.WindowManager;
import android.webkit.WebSettings;
import android.webkit.WebView;

/**
 * Pivot on the TV: a WebView floated beside whatever is playing.
 *
 *   am start-foreground-service -n app.courtside.pivot/.OverlayService -a show --es url URL [--es side left|right] [--ef width 0.32]
 *   am stopservice -n app.courtside.pivot/.OverlayService
 *
 * width 1 covers the whole screen: Courtside has moved the video into a window beside the panel, and the page draws
 * the panel, black bars around the video, and a clear hole it shows through.
 *
 * The window never takes focus, so the remote keeps driving the video app. It only loads Courtside
 * through the ADB tunnel (http://127.0.0.1), never another site.
 */
public class OverlayService extends Service {
    private static final String CHANNEL = "pivot";
    /** The overlay on screen, for RemoteSwitch (hold Back to move the remote into Pivot and back); null when hidden. */
    static OverlayService current;
    private WindowManager windows;
    private WebView web;
    private WindowManager.LayoutParams params;
    boolean panelFocused;

    static boolean showing() {
        return current != null && current.web != null;
    }

    /**
     * Give the remote to Pivot's panel (its controls: pause, nudge, sync, "I just saw a basket") or back to the video.
     * The window only takes focus while the panel has the remote, so YouTube TV keeps it the rest of the time.
     */
    void setPanelFocus(boolean on) {
        if (web == null) return;
        panelFocused = on;
        if (on) params.flags &= ~WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE;
        else params.flags |= WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE;
        windows.updateViewLayout(web, params);
        if (on) {
            web.setFocusable(true);
            web.setFocusableInTouchMode(true);
            web.requestFocus();
        }
        web.evaluateJavascript("window.pivotRemote && pivotRemote(" + on + ")", null);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        foreground();
        if (intent == null || "hide".equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        String url = intent.getStringExtra("url");
        if (!allowed(url)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        boolean left = "left".equals(intent.getStringExtra("side"));
        float width = intent.getFloatExtra("width", 0.32f);
        show(url, left, width >= 1f ? 1f : Math.max(0.2f, Math.min(0.5f, width)));
        return START_NOT_STICKY;
    }

    static boolean allowed(String url) {
        if (url == null) return false;
        Uri uri = Uri.parse(url);
        return "http".equals(uri.getScheme()) && "127.0.0.1".equals(uri.getHost());
    }

    private void foreground() {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Pivot", NotificationManager.IMPORTANCE_MIN));
        Notification notification = new Notification.Builder(this, CHANNEL)
                .setContentTitle("Watching with Pivot")
                .setSmallIcon(android.R.drawable.ic_media_play)
                .build();
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(1, notification);
        }
    }

    private void show(String url, boolean left, float fraction) {
        if (windows == null) windows = getSystemService(WindowManager.class);
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        int width = fraction >= 1f ? WindowManager.LayoutParams.MATCH_PARENT : Math.round(metrics.widthPixels * fraction);
        if (web == null) {
            web = new WebView(this);
            web.setBackgroundColor(Color.TRANSPARENT);
            WebSettings settings = web.getSettings();
            settings.setJavaScriptEnabled(true);
            settings.setDomStorageEnabled(true);
            settings.setMediaPlaybackRequiresUserGesture(true);
            web.setWebViewClient(new CourtsideOnly());
            web.addJavascriptInterface(new PanelBridge(this), "CourtsidePanel");
            params = new WindowManager.LayoutParams(width, WindowManager.LayoutParams.MATCH_PARENT,
                    WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN | WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED,
                    PixelFormat.TRANSLUCENT);
            params.gravity = (left ? Gravity.START : Gravity.END) | Gravity.TOP;
            windows.addView(web, params);
            current = this;
            panelFocused = false;
            int slide = fraction >= 1f ? metrics.widthPixels / 3 : width;
            web.setTranslationX(left ? -slide : slide);
            web.animate().translationX(0).setDuration(350).start();
        } else {
            params.width = width;
            params.gravity = (left ? Gravity.START : Gravity.END) | Gravity.TOP;
            windows.updateViewLayout(web, params);
        }
        if (!url.equals(web.getUrl())) web.loadUrl(url);
    }

    @Override
    public void onDestroy() {
        if (current == this) current = null;
        if (web != null) {
            windows.removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
