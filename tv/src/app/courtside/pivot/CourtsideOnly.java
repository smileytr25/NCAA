package app.courtside.pivot;

import android.webkit.WebView;
import android.webkit.WebViewClient;

/** Keeps the overlay on Courtside: any other link is refused. */
public class CourtsideOnly extends WebViewClient {
    @Override
    public boolean shouldOverrideUrlLoading(WebView view, String target) {
        return !OverlayService.allowed(target);
    }
}
