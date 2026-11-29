/** Messages to the macOS app (desktop/Courtside.swift). Every call is a no-op in a plain browser. */

export function isDesktop() {
    return typeof window !== "undefined" && Boolean(window.webkit?.messageHandlers?.courtside);
}

export function desktopPost(action, body = {}) {
    if (!isDesktop()) return false;
    window.webkit.messageHandlers.courtside.postMessage({ action, ...body });
    return true;
}

export function pivotPath(gameid) {
    return `/pivot/${encodeURIComponent(gameid)}`;
}

function title(game) {
    return game?.away_team && game?.home_team ? `${game.away_team} at ${game.home_team}` : "This game";
}

/** Tell the app you're watching ``game``: its menu bar icon appears with "Watch with Pivot". */
export function announceWatching(game) {
    if (game?.gameid) desktopPost("watching", { gameid: game.gameid, title: title(game) });
}

/** Slide Pivot's panel out on the Mac; in a browser, a narrow popup window does the same job. */
export function openPivot(game) {
    if (!game?.gameid) return;
    if (desktopPost("openPivot", { gameid: game.gameid, title: title(game) })) return;
    window.open(pivotPath(game.gameid), `pivot-${game.gameid}`, "popup,width=400,height=880");
}
