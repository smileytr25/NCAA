export function formatUpdateTime(value) {
    const timestamp = new Date(value ?? NaN);
    if (!Number.isFinite(timestamp.getTime())) return null;
    return timestamp.toLocaleString(undefined, {
        month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short",
    });
}

export function scoreSyncHealth(status, now, unavailable = false) {
    if (unavailable) return "unavailable";
    if (!status) return "connecting";
    if (status.succeeded === false) return "failed";
    const last = Date.parse(status.last_success_at ?? status.last_completed_at);
    const cadence = status.interval_seconds * 1000;
    if (Number.isFinite(cadence) && Number.isFinite(last) && now - last > cadence * 2) return "stale";
    return status.succeeded ? "current" : "waiting";
}

export function liveProbabilityMatches(game, series) {
    const last = series?.points?.at(-1);
    return game.score_status === "in_progress" && series?.live === true && !series.final && Boolean(last)
        && Number(last.a) === Number(game.away_points) && Number(last.h) === Number(game.home_points);
}
