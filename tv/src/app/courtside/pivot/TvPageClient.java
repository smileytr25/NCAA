package app.courtside.pivot;

import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;

/** The TV app's pages: Courtside only, and the waiting screen whenever no server can be reached. */
public class TvPageClient extends CourtsideOnly {
    private final CourtsideActivity activity;

    TvPageClient(CourtsideActivity activity) {
        this.activity = activity;
    }

    /** Only Courtside: the Mac or the cloud server (Servers.allowed). */
    @Override
    public boolean shouldOverrideUrlLoading(WebView view, String target) {
        return !Servers.allowed(target);
    }

    @Override
    public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
        if (request.isForMainFrame()) activity.showWaiting();
    }

    @Override
    public void onPageFinished(WebView view, String url) {
        activity.loaded(url);
    }
}
