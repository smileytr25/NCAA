/** "2H 4:25" for a moment ``t`` seconds after tipoff. */
export function gameClock(t) {
    const period = t < 1200 ? 1 : t < 2400 ? 2 : 3 + Math.floor((t - 2400) / 300);
    const end = period <= 2 ? period * 1200 : 2400 + (period - 2) * 300;
    const left = Math.max(0, Math.round(end - t));
    const label = period === 1 ? "1H" : period === 2 ? "2H" : `OT${period > 3 ? period - 2 : ""}`;
    return `${label} ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
}

/** The series from ``us``'s side: probability, and score as us–them. */
export function fromSide(series, us) {
    const flip = us === series.home;
    return series.points.map((point) => ({ ...point, p: flip ? 1 - point.p : point.p, us: flip ? point.h : point.a, them: flip ? point.a : point.h }));
}
