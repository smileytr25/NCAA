// Explicit Courtside reconstruction of the published 2025 Hammer graphic.
// Side lines extend upward: higher efficiency never disqualifies a team.
export const DEFAULT_TRAPEZOID = Object.freeze({ floor: 25, slow: 62, fast: 70, slope: 6.4, near: 2 });

export function trapezoidPosition(point, config = DEFAULT_TRAPEZOID) {
    if (!point || !Number.isFinite(point.tempo) || !Number.isFinite(point.net_rating)) return null;
    const required = config.floor + config.slope * Math.max(0, config.slow - point.tempo, point.tempo - config.fast);
    const rawGap = point.net_rating - required;
    const gap = Math.abs(rawGap) < 1e-9 ? 0 : rawGap;
    return { status: gap >= -1e-9 ? "inside" : gap >= -config.near - 1e-9 ? "near" : "outside",
        required, gap, label: gap >= -1e-9 ? "Inside study trapezoid" : gap >= -config.near - 1e-9 ? "Near study trapezoid" : "Outside study trapezoid" };
}

export function trapezoidOutline(config, ceiling) {
    const spread = Math.max(0, ceiling - config.floor) / config.slope;
    return [[config.slow, config.floor], [config.fast, config.floor],
        [config.fast + spread, ceiling], [config.slow - spread, ceiling]];
}

export function trapezoidStudyQuestion(point, position, config = DEFAULT_TRAPEZOID) {
    if (!point || !position) return "Complete tempo and adjusted-margin data is needed for a study question.";
    const margin = `${point.net_rating >= 0 ? "+" : ""}${point.net_rating.toFixed(1)}`;
    const weaker = Number.isFinite(point.off_rating_rank) && Number.isFinite(point.def_rating_rank)
        ? point.off_rating_rank > point.def_rating_rank ? "shot creation" : "defensive stops" : "possession efficiency";
    if (point.tempo > config.fast) return `${point.team} plays at ${point.tempo.toFixed(1)} tempo; this reference requires +${position.required.toFixed(1)} margin there, versus its ${margin}. Can its ${weaker} hold up when an opponent removes the first transition chance?`;
    if (point.tempo < config.slow) return `${point.team} plays at ${point.tempo.toFixed(1)} tempo; this reference requires +${position.required.toFixed(1)} there, versus its ${margin}. Can it preserve ${weaker} when forced into quicker possessions?`;
    if (position.gap < 0) return `${point.team} is ${Math.abs(position.gap).toFixed(1)} margin points below the reference at ${point.tempo.toFixed(1)} tempo. Which repeatable improvement in ${weaker} could close that measured gap?`;
    return `${point.team} clears this reference by ${position.gap.toFixed(1)} margin points at ${point.tempo.toFixed(1)} tempo. Can its ${weaker} survive both a slowed half-court game and early-offense pressure?`;
}
