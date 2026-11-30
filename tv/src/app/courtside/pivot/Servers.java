package app.courtside.pivot;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.ConnectException;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.util.regex.Pattern;

/**
 * Where the TV app's pages come from.
 *
 * The Mac first: its Courtside, through the ADB tunnel (127.0.0.1:4310), has everything, Watch with Pivot included.
 * When the Mac is off, the address the Mac set up (``cloud``): the static site on GitHub Pages (no key: the games,
 * forecast and teams, with live scores from ESPN), or a cloud server (with its access ``key``). The Mac stores it here
 * once over ADB:
 *
 *   am start -n app.courtside.pivot/.CourtsideActivity --es cloud https://… --es key …
 */
final class Servers {
    static final String LOCAL = "http://127.0.0.1:4310";
    private static final String PREFS = "servers";
    private static volatile String cloudHost;

    private Servers() {}

    static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** The cloud server's base URL (no trailing slash), or null when none is set up. */
    static String cloud(Context context) {
        String value = prefs(context).getString("cloud", null);
        cloudHost = value == null ? null : Uri.parse(value).getHost();
        return value;
    }

    static String key(Context context) {
        return prefs(context).getString("key", "");
    }

    /** Save the cloud server (https only) and its key; returns whether they were accepted. */
    static boolean save(Context context, String cloud, String key) {
        if (cloud == null || !"https".equals(Uri.parse(cloud).getScheme())) return false;
        if (key == null) key = "";
        String base = cloud.endsWith("/") ? cloud.substring(0, cloud.length() - 1) : cloud;
        prefs(context).edit().putString("cloud", base).putString("key", key).apply();
        cloudHost = Uri.parse(base).getHost();
        return true;
    }

    /** Pages may only be Courtside: the Mac through the tunnel, or the cloud server over https. */
    static boolean allowed(String url) {
        if (url == null) return false;
        Uri uri = Uri.parse(url);
        if ("http".equals(uri.getScheme()) && "127.0.0.1".equals(uri.getHost())) return true;
        return "https".equals(uri.getScheme()) && cloudHost != null && cloudHost.equals(uri.getHost());
    }

    // ---- The Mac itself (for Watch with Pivot from the static site) ----

    private static final Pattern PRIVATE_IPV4 = Pattern.compile(
            "^(10\\.\\d{1,3}|192\\.168|172\\.(1[6-9]|2\\d|3[01]))\\.\\d{1,3}\\.\\d{1,3}$");

    /** The Mac's address on the home network, as the Mac gave it (``--es mac``), or null. */
    static String macAddress(Context context) {
        return prefs(context).getString("mac", null);
    }

    static void saveMac(Context context, String address) {
        if (address != null && PRIVATE_IPV4.matcher(address).matches()) prefs(context).edit().putString("mac", address).apply();
    }

    /**
     * Whether the Mac is awake on the network: macOS's AirPlay receiver listens on 7000 and 5000, and even a refused
     * connection means something answered. Silence on both means it's off, asleep, or away.
     */
    static boolean hostAwake(String address) {
        for (int port : new int[]{7000, 5000}) {
            Socket socket = new Socket();
            try {
                socket.connect(new InetSocketAddress(address, port), 1500);
                return true;
            } catch (ConnectException refused) {
                return true;
            } catch (Exception silent) {
                // Try the next port.
            } finally {
                try { socket.close(); } catch (Exception ignored) { }
            }
        }
        return false;
    }

    // ---- March Lab's notebook, kept on the TV so the saved games are here with the Mac off ----

    static String notebook(Context context) {
        return prefs(context).getString("notebook", "");
    }

    /** Copy the Mac's notebook (``/api/march/notebook``) onto the TV; called while the Mac is connected. */
    static void copyNotebook(Context context) {
        String body = get(LOCAL + "/api/march/notebook", null, 5000);
        if (body != null && body.length() < 4 * 1024 * 1024 && body.contains("\"entries\"")) {
            prefs(context).edit().putString("notebook", body).apply();
        }
    }

    /** An HTTP request's body whatever its status (the Mac's errors are JSON with a message), or null. */
    static String send(String method, String url, String body, int timeout) {
        HttpURLConnection connection = null;
        try {
            connection = open(url, null, timeout);
            connection.setRequestMethod(method);
            if (body != null) {
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json");
                OutputStream out = connection.getOutputStream();
                out.write(body.getBytes("UTF-8"));
                out.close();
            }
            int code = connection.getResponseCode();
            InputStream stream = code >= 400 ? connection.getErrorStream() : connection.getInputStream();
            if (stream == null) return null;
            StringBuilder text = new StringBuilder();
            BufferedReader reader = new BufferedReader(new InputStreamReader(stream, "UTF-8"));
            for (String line; (line = reader.readLine()) != null; ) text.append(line);
            reader.close();
            return text.toString();
        } catch (Exception error) {
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    /** Whether the Mac's Courtside answers (quickly: this runs at launch). */
    static boolean localUp() {
        return status(LOCAL + "/", null, 1500) == 200;
    }

    /** An HTTP GET's status code, or -1; ``key`` is sent as the cloud's access header when given. */
    static int status(String url, String key, int timeout) {
        HttpURLConnection connection = null;
        try {
            connection = open(url, key, timeout);
            return connection.getResponseCode();
        } catch (Exception error) {
            return -1;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    /** An HTTP GET's body, or null. */
    static String get(String url, String key, int timeout) {
        HttpURLConnection connection = null;
        try {
            connection = open(url, key, timeout);
            if (connection.getResponseCode() != 200) return null;
            StringBuilder body = new StringBuilder();
            BufferedReader reader = new BufferedReader(new InputStreamReader(connection.getInputStream(), "UTF-8"));
            for (String line; (line = reader.readLine()) != null; ) body.append(line);
            reader.close();
            return body.toString();
        } catch (Exception error) {
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static HttpURLConnection open(String url, String key, int timeout) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(timeout);
        connection.setReadTimeout(timeout);
        connection.setInstanceFollowRedirects(false);
        if (key != null && !key.isEmpty()) connection.setRequestProperty("X-Courtside-Key", key);
        return connection;
    }
}
