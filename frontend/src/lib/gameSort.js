function rankValue(rank) {
    const value = Number(rank);
    return Number.isFinite(value) && value > 0 ? value : 101;
}

export function marqueeValue(game) {
    return rankValue(game.away_kenpom_rank) + rankValue(game.home_kenpom_rank);
}

function timeValue(game) {
    const value = new Date(game.espn_scheduled_at || `${String(game.date).slice(0, 10)}T23:59:59Z`).getTime();
    return Number.isFinite(value) ? value : Number.MAX_SAFE_INTEGER;
}

export function sortGames(games, mode = "time") {
    return [...games].sort((left, right) => {
        const primary = mode === "marquee"
            ? marqueeValue(left) - marqueeValue(right)
            : timeValue(left) - timeValue(right);
        if (primary) return primary;
        const byTime = timeValue(left) - timeValue(right);
        if (byTime) return byTime;
        return `${left.away_team || ""} ${left.home_team || ""}`.localeCompare(`${right.away_team || ""} ${right.home_team || ""}`);
    });
}

// Marquee: best combined KenPom ranks first (a tracked team uses its own rank).
// Date: earliest first. Team: A to Z. Reverse flips any of them.
export function sortSaved(items, sort, reverse = false) {
    const key = {
        marquee: (item) => item.kind === "game" ? marqueeValue(item) : rankValue(item.kenpom_rank),
        date: (item) => String(item.date || "").slice(0, 10) || "9999",
        team: (item) => item.title || item.team || "",
    }[sort];
    return [...items].sort((left, right) => {
        const a = key(left), b = key(right);
        const primary = typeof a === "number" ? a - b : a.localeCompare(b);
        return (reverse ? -primary : primary) || String(left.title).localeCompare(String(right.title));
    });
}
