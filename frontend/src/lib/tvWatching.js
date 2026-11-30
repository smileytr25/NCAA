/**
 * When the TV starts Watch with Pivot (the Mac's server drives it: utility/tv_app.py), the Mac app puts up its Pivot
 * menu for that game too, just as when you open a live game here: the menu bar icon, with "Watch with Pivot" to slide
 * the panel out on the Mac and keep it in step with the TV. The Mac app's window checks the TV's watch every few
 * seconds. Only in the Mac app (desktop.js is a no-op elsewhere).
 */
import { apiLink } from "../services/apiClient";
import { desktopPost, isDesktop, newTvWatch } from "./desktop";

const EVERY_MS = 4000;

export function installTvWatching() {
    if (!isDesktop()) return;
    let announced = null;
    const check = async () => {
        try {
            const status = await fetch(apiLink("/tv/watch"), { cache: "no-store" }).then((response) => response.json());
            const game = newTvWatch(status, announced);
            if (game) {
                announced = game.gameid;
                desktopPost("watching", game);
            }
        } catch { /* The next check tries again. */ }
    };
    check();
    setInterval(check, EVERY_MS);
}
