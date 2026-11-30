package app.courtside.pivot;

/**
 * Off the main thread: is the Mac up? If not, is the fallback really Courtside (a static site's data, or a cloud
 * server's health check)? Then hands the activity the server to load. With neither, it loads the Mac's address, which
 * fails into the waiting screen and tries again.
 */
final class ServerProbe extends Thread {
    private final CourtsideActivity activity;
    private final String cloud;

    ServerProbe(CourtsideActivity activity, String cloud) {
        super("courtside-probe");
        this.activity = activity;
        this.cloud = cloud;
    }

    @Override
    public void run() {
        String base = Servers.LOCAL;
        boolean local = Servers.localUp();
        if (local) Servers.copyNotebook(activity);  // March Lab's saved games, for when the Mac is off.
        if (!local && cloud != null && (Servers.status(cloud + "/data/manifest.json", null, 4000) == 200
                || Servers.status(cloud + "/api/health", null, 4000) == 200)) {
            base = cloud;
        }
        activity.runOnUiThread(new Chosen(activity, base));
    }

    /** Back on the main thread with the chosen server. */
    static final class Chosen implements Runnable {
        private final CourtsideActivity activity;
        private final String base;

        Chosen(CourtsideActivity activity, String base) {
            this.activity = activity;
            this.base = base;
        }

        @Override
        public void run() {
            activity.serverChosen(base);
        }
    }
}
