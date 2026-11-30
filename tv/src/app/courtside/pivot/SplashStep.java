package app.courtside.pivot;

/** One step of the launch screen (assets/splash.html), on the main thread: say what's happening, fade out, or load. */
final class SplashStep implements Runnable {
    static final int SAY = 0, FINISH = 1, LOAD = 2;
    private final CourtsideActivity activity;
    private final int kind;
    private final String value;

    SplashStep(CourtsideActivity activity, int kind, String value) {
        this.activity = activity;
        this.kind = kind;
        this.value = value;
    }

    @Override
    public void run() {
        if (kind == SAY) activity.splashSay(value);
        else if (kind == FINISH) activity.splashFinish(value);
        else activity.load(value);
    }
}
