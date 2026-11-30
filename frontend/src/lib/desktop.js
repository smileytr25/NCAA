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

/** False for a finished game ESPN never posted plays for (the server's ``no_play_by_play``): Pivot has nothing to replay. */
export function pivotAvailable(game) {
    return Boolean(game?.gameid) && game.no_play_by_play !== true;
}

/** Tell the app you're watching ``game``: its menu bar icon appears with "Watch with Pivot". */
export function announceWatching(game) {
    if (pivotAvailable(game)) desktopPost("watching", { gameid: game.gameid, title: title(game) });
}

/** Slide Pivot's panel out on the Mac; in a browser, a narrow popup window does the same job. */
export function openPivot(game) {
    if (!pivotAvailable(game)) return;
    if (desktopPost("openPivot", { gameid: game.gameid, title: title(game) })) return;
    window.open(pivotPath(game.gameid), `pivot-${game.gameid}`, "popup,width=400,height=880");
}

/** The game to announce from the TV (lib/tvWatching.js)'s watch status, or null (nothing new, or nothing started). */
export function newTvWatch(status, announced) {
    if (!status?.gameid || !["playing", "pivot", "done"].includes(status.state)) return null;
    if (status.gameid === announced) return null;
    const matchup = /^\d{4}-\d{2}-\d{2}-(.+)-vs-(.+)-[a-z]$/.exec(status.gameid);  // "2026-11-10-Kansas-vs-Kentucky-m"
    return { gameid: status.gameid, title: status.title || (matchup ? `${matchup[1]} at ${matchup[2]}` : "This game") };
}
