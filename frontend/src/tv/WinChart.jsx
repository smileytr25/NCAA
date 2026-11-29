/** Shared by the TV and phone game screens. */
/** The win-probability line: away's chance, above the middle when they're favored, in each team's color. */
export default function WinChart({ series, height = 170 }) {
    const points = series?.points || [];
    if (points.length < 2) return null;
    const W = 560, H = 190, total = Math.max(series.game_seconds || 2400, points[points.length - 1].t || 0);
    const x = (t) => (Math.min(t, total) / total) * W;
    const y = (p) => (1 - p) * H;
    let line = `M0,${y(points[0].p)}`;
    for (let i = 1; i < points.length; i++) line += ` H${x(points[i].t).toFixed(1)} V${y(points[i].p).toFixed(1)}`;
    const end = x(points[points.length - 1].t);
    const area = `${line} H${end} V${H / 2} H0 Z`;
    // Halves are 20 minutes, overtimes 5.
    const halves = [1200, ...Array.from({ length: Math.max(0, (series.periods || 2) - 2) }, (_, i) => 2400 + i * 300)].map(x);
    return <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="block w-full" style={{ height }} role="img" aria-label="Win probability through the game">
        <defs>
            <clipPath id="tv-wp-top"><rect x="0" y="0" width={W} height={H / 2} /></clipPath>
            <clipPath id="tv-wp-bottom"><rect x="0" y={H / 2} width={W} height={H / 2} /></clipPath>
        </defs>
        <line x1="0" x2={W} y1={H / 2} y2={H / 2} stroke="rgb(255 255 255 / 0.18)" strokeDasharray="4 5" vectorEffect="non-scaling-stroke" />
        {halves.map((value) => <line key={value} x1={value} x2={value} y1="0" y2={H} stroke="rgb(255 255 255 / 0.1)" vectorEffect="non-scaling-stroke" />)}
        <path d={area} fill="var(--viz-away)" opacity="0.28" clipPath="url(#tv-wp-top)" />
        <path d={area} fill="var(--viz-home)" opacity="0.28" clipPath="url(#tv-wp-bottom)" />
        <path d={line} fill="none" stroke="var(--viz-away)" strokeWidth="3" clipPath="url(#tv-wp-top)" vectorEffect="non-scaling-stroke" />
        <path d={line} fill="none" stroke="var(--viz-home)" strokeWidth="3" clipPath="url(#tv-wp-bottom)" vectorEffect="non-scaling-stroke" />
    </svg>;
}

