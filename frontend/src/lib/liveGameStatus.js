export function liveGameStatus(game) {
    if (game.score_status !== "in_progress") return null;
    if (game.espn_status_name === "STATUS_DELAYED") return "Delayed";
    if (game.espn_status_name === "STATUS_HALFTIME") return "Halftime";
    const period = Number(game.espn_status_period);
    const phase = period === 1 ? "1st half" : period === 2 ? "2nd half"
        : period > 2 ? (period === 3 ? "Overtime" : `${period - 2}OT`) : "In progress";
    const clock = game.espn_status_display_clock;
    return `${phase}${clock ? ` · ${clock} left` : ""}`;
}
