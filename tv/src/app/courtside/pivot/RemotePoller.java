package app.courtside.pivot;

import android.net.Uri;

import org.json.JSONObject;

/**
 * The phone's remote: while the TV app is open, check in with the cloud server every couple of seconds (saying which
 * page is up) and open whatever page the phone sent. See utility/remote.py.
 */
final class RemotePoller extends Thread {
    private static final long EVERY_MS = 2500;
    private final CourtsideActivity activity;
    private final String cloud;
    private final String key;
    private volatile boolean running = true;
    private int after = -1;

    RemotePoller(CourtsideActivity activity, String cloud, String key) {
        super("courtside-remote");
        this.activity = activity;
        this.cloud = cloud;
        this.key = key;
        setDaemon(true);
    }

    void finish() {
        running = false;
        interrupt();
    }

    @Override
    public void run() {
        while (running) {
            String body = Servers.get(cloud + "/api/remote/tv/next?after=" + after + "&path="
                    + Uri.encode(activity.currentPath()), key, 5000);
            try {
                if (body != null) {
                    JSONObject reply = new JSONObject(body);
                    JSONObject command = reply.optJSONObject("command");
                    after = reply.optInt("latest", after < 0 ? 0 : after);
                    if (command != null) activity.runOnUiThread(new Open(activity, command.optString("path")));
                }
                Thread.sleep(EVERY_MS);
            } catch (InterruptedException stop) {
                return;
            } catch (Exception ignored) {
                // A bad reply: try again next time.
            }
        }
    }

    static final class Open implements Runnable {
        private final CourtsideActivity activity;
        private final String path;

        Open(CourtsideActivity activity, String path) {
            this.activity = activity;
            this.path = path;
        }

        @Override
        public void run() {
            activity.openPath(path);
        }
    }
}
