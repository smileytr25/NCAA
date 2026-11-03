import { useEffect, useId, useRef, useState } from "react";
import { formatDate } from "../../lib/api";

const COLORS = ["var(--color-accent)", "var(--color-chart-2)", "var(--color-chart-3)", "var(--color-slate-400)"];
const GROUPS = {
    accuracy: { label: "Winners & upsets", percent: true, series: [["winner_accuracy", "Winner accuracy"], ["upset_accuracy", "Upset accuracy"], ["upset_precision", "Precision"], ["upset_recall", "Recall"]] },
    error: { label: "Scoring error", series: [["score_mae", "MAE"], ["score_rmse", "RMSE"], ["pinball_loss", "Quantile loss"]] },
    coverage: { label: "Distribution coverage", percent: true, series: [["coverage50", "50% interval"], ["coverage80", "80% interval"], ["coverage90", "90% interval"]] },
};

export default function EvaluationTrend({ cumulative = [], daily = [] }) {
    const [group, setGroup] = useState("accuracy");
    const [mode, setMode] = useState("cumulative");
    const [active, setActive] = useState(null);
    const [width, setWidth] = useState(720);
    const container = useRef(null);
    const titleId = useId();
    useEffect(() => {
        const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width)));
        observer.observe(container.current);
        return () => observer.disconnect();
    }, []);
    const rows = mode === "cumulative" ? cumulative : daily;
    const config = GROUPS[group];
    const current = rows[Math.min(active ?? rows.length - 1, rows.length - 1)];
    const height = 250, left = 36, right = width - 12, top = 15, bottom = 218;
    const dateValue = (day) => Date.parse(`${day}T12:00:00Z`);
    const firstDate = rows.length ? dateValue(rows[0].date) : 0;
    const lastDate = rows.length ? dateValue(rows[rows.length - 1].date) : 0;
    const x = (row) => lastDate === firstDate ? (left + right) / 2 : left + ((dateValue(row.date) - firstDate) / (lastDate - firstDate)) * (right - left);
    const allValues = rows.flatMap((row) => config.series.map(([key]) => row[key])).filter(Number.isFinite);
    const ceiling = config.percent ? 1 : Math.max(5, Math.ceil(Math.max(0, ...allValues) / 5) * 5);
    const y = (value) => bottom - (value / ceiling) * (bottom - top);
    const display = (value) => value == null ? "—" : config.percent ? `${Math.round(value * 100)}%` : value.toFixed(1);
    function inspect(event) {
        const bounds = event.currentTarget.getBoundingClientRect();
        const position = (event.clientX - bounds.left) * width / bounds.width;
        const nearest = rows.reduce((best, row, i) => Math.abs(x(row) - position) < Math.abs(x(rows[best]) - position) ? i : best, 0);
        setActive(nearest);
    }
    return <section className="rounded-xl border border-white/10 bg-surface p-4 sm:p-6" aria-labelledby={titleId}>
        <div className="flex flex-wrap items-start justify-between gap-4"><div><h2 id={titleId} className="text-lg font-semibold text-white">The season, measured</h2><p className="mt-1 text-xs leading-5 text-slate-400">{mode === "cumulative" ? "Season-to-date results at each game date." : "Each date’s games only; small samples can swing sharply."} {group === "coverage" ? "Coverage should match each interval’s stated percentage." : config.percent ? "Higher is better." : "Lower is better · points."}</p></div><div className="flex rounded-lg border border-white/10 bg-canvas p-1">{[["cumulative", "Season to date"], ["daily", "By day"]].map(([key, label]) => <button key={key} type="button" aria-pressed={mode === key} onClick={() => { setMode(key); setActive(null); }} className={`rounded-md px-3 py-2 text-xs ${mode === key ? "bg-accent text-on-accent" : "text-slate-400"}`}>{label}</button>)}</div></div>
        <div className="mt-5 flex flex-wrap gap-2" aria-label="Metric group">{Object.entries(GROUPS).map(([key, value]) => <button key={key} type="button" aria-pressed={group === key} onClick={() => { setGroup(key); setActive(null); }} className={`rounded-full border px-3 py-2 text-xs ${group === key ? "border-accent/40 bg-accent/10 text-accent" : "border-white/10 text-slate-400 hover:text-white"}`}>{value.label}</button>)}</div>
        <div className="mt-5 flex min-h-14 flex-wrap items-start justify-between gap-3"><span className="text-xs text-slate-500">{current ? formatDate(current.date) : "No results yet"}<span className="mt-1 block text-[10px]">{current?.games || 0} evaluated games</span></span><div className="flex flex-wrap gap-x-4 gap-y-2">{config.series.map(([key, label], i) => <span key={key} className="text-[11px] text-slate-400"><i className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full" style={{ background: COLORS[i] }} />{label} <strong className="ml-1 font-semibold tabular-nums text-white">{display(current?.[key])}</strong></span>)}</div></div>
        <div ref={container} tabIndex={0} role="group" aria-label="Season trend chart. Use left and right arrows to inspect dates." onKeyDown={(event) => {
            if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key) || !rows.length) return;
            event.preventDefault();
            setActive(event.key === "Home" ? 0 : event.key === "End" ? rows.length - 1 : Math.max(0, Math.min(rows.length - 1, (active ?? rows.length - 1) + (event.key === "ArrowRight" ? 1 : -1))));
        }}>
            <svg viewBox={`0 0 ${width} ${height}`} className="block w-full overflow-visible" role="img" aria-label={`${config.label} throughout the season`} onPointerMove={rows.length ? inspect : undefined} onPointerLeave={() => setActive(null)}>
                {[0, 1, 2, 3, 4].map((tick) => { const value = ceiling * tick / 4; return <g key={tick}><line x1={left} x2={right} y1={y(value)} y2={y(value)} stroke="currentColor" className="text-white/[0.06]" /><text x={left - 9} y={y(value) + 3} textAnchor="end" fontSize="10" fill="var(--color-slate-500)">{config.percent ? `${Math.round(value * 100)}%` : value.toFixed(0)}</text></g>; })}
                {config.series.map(([key], i) => {
                    let started = false;
                    const path = rows.map((row) => { if (!Number.isFinite(row[key])) { started = false; return ""; } const part = `${started ? "L" : "M"}${x(row)},${y(row[key])}`; started = true; return part; }).join(" ");
                    return <g key={key}><path d={path} fill="none" stroke={COLORS[i]} strokeWidth="2" strokeDasharray={i === 1 ? "6 4" : i === 2 ? "2 4" : i === 3 ? "8 3 2 3" : undefined} strokeLinejoin="round" strokeLinecap="round" />{current && Number.isFinite(current[key]) && <circle cx={x(current)} cy={y(current[key])} r="4" fill={COLORS[i]} stroke="var(--color-surface)" strokeWidth="2" />}</g>;
                })}
                {current && <line x1={x(current)} x2={x(current)} y1={top} y2={bottom} stroke="var(--color-slate-400)" strokeOpacity=".25" strokeDasharray="3 5" />}
                {rows.length > 0 && <><text x={left} y="244" fontSize="10" fill="var(--color-slate-500)">{formatDate(rows[0].date)}</text>{rows.length > 1 && <text x={right} y="244" textAnchor="end" fontSize="10" fill="var(--color-slate-500)">{formatDate(rows[rows.length - 1].date)}</text>}</>}
                {rows.length === 0 && <text x={width / 2} y="120" textAnchor="middle" fontSize="12" fill="var(--color-slate-400)">Trends appear as scored forecasts accumulate</text>}
            </svg>
        </div>
        <details className="mt-3 text-xs text-slate-500"><summary className="cursor-pointer hover:text-accent">View chart data</summary><div className="mt-3 max-h-72 overflow-auto"><table className="w-full text-left"><thead><tr><th className="p-2">Date</th>{config.series.map(([key, label]) => <th key={key} className="p-2 text-right">{label}</th>)}</tr></thead><tbody>{rows.map((row) => <tr key={row.date} className="border-t border-white/5"><td className="whitespace-nowrap p-2">{formatDate(row.date)}</td>{config.series.map(([key]) => <td key={key} className="p-2 text-right tabular-nums">{display(row[key])}</td>)}</tr>)}</tbody></table></div></details>
    </section>;
}
