package app.courtside.pivot;

import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.webkit.JavascriptInterface;

/**
 * The Pivot panel's way out (``window.CourtsidePanel`` in the overlay): its X closes Pivot and brings Courtside back
 * in front of YouTube TV, on the screen it was left on (the activity is singleTask, so its task comes forward as it
 * was). The Mac does this more fully when it's there (it also stops YouTube TV); this works without it.
 */
public class PanelBridge implements Runnable {
    private final OverlayService overlay;
    private final Handler main = new Handler(Looper.getMainLooper());

    PanelBridge(OverlayService overlay) {
        this.overlay = overlay;
    }

    @JavascriptInterface
    public void close() {
        main.post(this);
    }

    @Override
    public void run() {
        Intent open = new Intent(overlay, CourtsideActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
        try {
            overlay.startActivity(open);
        } catch (RuntimeException ignored) {
            // Courtside can't come forward: still take Pivot away.
        }
        overlay.stopSelf();
    }
}
