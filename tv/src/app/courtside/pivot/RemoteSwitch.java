package app.courtside.pivot;

import android.accessibilityservice.AccessibilityService;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityEvent;

/**
 * Hold Back to move the remote between the game and Pivot's panel. While Pivot is on screen, a hold (half a second)
 * gives the remote to the panel, or back to the video; a quick press still goes to YouTube TV as Back (and, while
 * the panel has the remote, returns it to the video). With Pivot off screen, nothing here touches any key.
 *
 * An accessibility service, because only that can see a key meant for another app. The Mac turns it on over ADB
 * when it shows Pivot (utility/tv_pivot.py); it listens to Back and nothing else.
 */
public class RemoteSwitch extends AccessibilityService implements Runnable {
    private static final long HOLD_MS = 450;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private boolean held;

    @Override
    protected boolean onKeyEvent(KeyEvent event) {
        if (event.getKeyCode() == KeyEvent.KEYCODE_BACK) Log.d("RemoteSwitch", "back " + event.getAction() + " repeat " + event.getRepeatCount() + " pivot " + OverlayService.showing());
        if (event.getKeyCode() != KeyEvent.KEYCODE_BACK || !OverlayService.showing()) return false;
        if (event.getAction() == KeyEvent.ACTION_DOWN) {
            if (event.getRepeatCount() == 0 && !event.isLongPress()) {
                held = false;
                handler.postDelayed(this, HOLD_MS);
            } else if (!held) {
                // Android marks a held key (long-press flag, or its repeats) before or around our timer: switch now.
                handler.removeCallbacks(this);
                run();
            }
            return true;
        }
        if (event.getAction() == KeyEvent.ACTION_UP) {
            handler.removeCallbacks(this);
            if (held) return true;
            OverlayService overlay = OverlayService.current;
            if (overlay != null && overlay.panelFocused) overlay.setPanelFocus(false);
            else performGlobalAction(GLOBAL_ACTION_BACK);
        }
        return true;
    }

    /** Held long enough: switch. */
    @Override
    public void run() {
        held = true;
        OverlayService overlay = OverlayService.current;
        if (overlay != null) overlay.setPanelFocus(!overlay.panelFocused);
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
    }

    @Override
    public void onInterrupt() {
    }
}
