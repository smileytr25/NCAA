/**
 * The TV app's own side (``window.CourtsideNative``, tv/MacBridge.java), available to the page whichever server it
 * came from: March Lab's saved games kept on the TV, and the Mac (is it there; Watch with Pivot through it). Absent in
 * a browser, where the page falls back to asking its own server.
 */

const bridge = () => (typeof window !== "undefined" ? window.CourtsideNative : undefined);
export const hasNative = () => Boolean(bridge());

let sequence = 0;

/** Call a bridge method that answers through a page callback with JSON; null when it doesn't answer in time. */
function call(method, ...args) {
    return new Promise((resolve) => {
        sequence += 1;
        const name = `__courtside${sequence}`;
        const timer = setTimeout(() => { delete window[name]; resolve(null); }, 25000);
        window[name] = (json) => {
            clearTimeout(timer);
            delete window[name];
            try { resolve(JSON.parse(json)); } catch { resolve(null); }
        };
        try { bridge()[method](...args, name); } catch { clearTimeout(timer); delete window[name]; resolve(null); }
    });
}

/** "connected", "closed" (the Mac is on, Courtside isn't open), "off", or "unknown". */
export const checkMac = () => call("checkMac").then((reply) => reply?.state || "unknown");
export const nativeWatch = (body) => call("watch", JSON.stringify(body));
export const nativeWatchStatus = () => call("watchStatus");

/** March Lab's notebook as last copied from the Mac (``{season, entries, updated_at}``), or null. */
export function nativeNotebook() {
    try {
        const text = bridge()?.notebook();
        const value = text ? JSON.parse(text) : null;
        return value && typeof value.entries === "object" ? value : null;
    } catch { return null; }
}

/** What to tell someone whose Mac isn't connected, by ``checkMac``'s answer. */
export function macPrompt(state) {
    if (state === "closed") return { title: "Open Courtside on your Mac", body: "Your Mac is on, but Courtside isn’t running. Open it, and the game starts here by itself." };
    if (state === "off") return { title: "Turn on your Mac", body: "Your Mac looks off or asleep. Wake it and open Courtside, and the game starts here by itself." };
    return { title: "Can’t find your Mac", body: "Make sure it’s on, on the same Wi‑Fi as this TV, with Courtside open. The game starts here by itself once it connects." };
}
