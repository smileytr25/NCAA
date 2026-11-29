/** Helpers for a game's ESPN view (``/games/:id/live``). */

/** "18-37" -> [18, 37]; null when it isn't a made-attempted pair. */
export function madeAttempted(value) {
    const match = /^(\d+)-(\d+)$/.exec(String(value ?? "").trim());
    return match ? [Number(match[1]), Number(match[2])] : null;
}

export function periodLabel(period) {
    if (period === 1) return "1st half";
    if (period === 2) return "2nd half";
    return period > 3 ? `OT${period - 2}` : "OT";
}

/** The live status line: "Halftime", "14:29 · 2nd half", "Final/OT", or ESPN's own text. */
export function statusLine(status) {
    if (!status) return null;
    if (status.completed) return status.detail || "Final";
    if (status.name === "STATUS_HALFTIME") return "Halftime";
    if (status.name === "STATUS_END_PERIOD" && status.period) return `End of ${periodLabel(status.period)}`;
    if (status.period && status.clock) return `${status.clock} · ${periodLabel(status.period)}`;
    return status.detail || null;
}

/** Line-score columns: 1st, 2nd, then OT1... for every period either team has a score in. */
export function lineScoreColumns(teams) {
    const count = Math.max(teams?.away?.linescores?.length || 0, teams?.home?.linescores?.length || 0, 2);
    return Array.from({ length: count }, (_, i) => (i === 0 ? "1st" : i === 1 ? "2nd" : count > 3 ? `OT${i - 1}` : "OT"));
}

const number = (value) => (value === null || value === undefined || value === "" || Number.isNaN(Number(value)) ? null : Number(value));

/**
 * The team-comparison rows: label, both display values, and both shares of a shared bar (null when a side is
 * missing). ``lower`` rows are ones where less is better (turnovers, fouls); the bar still shows the raw split.
 */
export const TEAM_STAT_ROWS = [
    { key: "fg_pct", label: "Field goal %", detail: "fg", percent: true },
    { key: "three_pct", label: "3-point %", detail: "three", percent: true },
    { key: "ft_pct", label: "Free throw %", detail: "ft", percent: true },
    { key: "reb", label: "Rebounds" },
    { key: "oreb", label: "Offensive rebounds" },
    { key: "ast", label: "Assists" },
    { key: "to", label: "Turnovers", lower: true },
    { key: "stl", label: "Steals" },
    { key: "blk", label: "Blocks" },
    { key: "paint", label: "Points in the paint" },
    { key: "fast_break", label: "Fast-break points" },
    { key: "off_turnovers", label: "Points off turnovers" },
    { key: "pf", label: "Fouls", lower: true },
];

export function teamStatRows(teams) {
    const away = teams?.away?.stats || {}, home = teams?.home?.stats || {};
    return TEAM_STAT_ROWS.flatMap((row) => {
        const a = number(away[row.key]), h = number(home[row.key]);
        if (a === null || h === null) return [];
        const total = a + h;
        const show = (value, stats) => (row.percent ? `${value}%` : String(value)) + (row.detail && stats[row.detail] ? ` · ${stats[row.detail]}` : "");
        return [{ ...row, away: a, home: h, awayText: show(a, away), homeText: show(h, home), awayShare: total ? a / total : 0.5,
            leader: a === h ? null : (a > h) !== Boolean(row.lower) ? "away" : "home" }];
    });
}

/** Box-score rows split into starters, bench, and those who haven't played. */
export function rotation(players) {
    const rows = players || [];
    return {
        starters: rows.filter((p) => p.starter && p.played),
        bench: rows.filter((p) => !p.starter && p.played).sort((a, b) => Number(b.min || 0) - Number(a.min || 0)),
        idle: rows.filter((p) => !p.played),
    };
}
