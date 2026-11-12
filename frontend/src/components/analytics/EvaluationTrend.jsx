import { useEffect, useId, useRef, useState } from "react";
import { formatDate } from "../../lib/api";
import Segmented from "../ui/Segmented";
import Disclosure from "../ui/Disclosure";

const COLORS = ["var(--color-accent)", "var(--color-chart-1)", "var(--color-chart-3)", "var(--color-slate-400)"];
const GROUPS = {
    accuracy: { label: "Winners and upsets", percent: true, series: [["winner_accuracy", "Winner accuracy"], ["upset_accuracy", "Upset accuracy"], ["upset_precision", "Precision"], ["upset_recall", "Recall"]] },
    error: { label: "Scoring error", series: [["score_mae", "MAE"], ["score_rmse", "RMSE"], ["pinball_loss", "Quantile loss"]] },
    coverage: { label: "Coverage", percent: true, series: [["coverage50", "50% interval"], ["coverage80", "80% interval"], ["coverage90", "90% interval"]] },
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
    const height = 260, left = 40, right = width - 8, top = 12, bottom = 226;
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
    return <section className="card p-5 sm:p-7" aria-labelledby={titleId}>
        <div className="flex flex-wrap items-start justify-between gap-4">
            <div><h2 id={titleId} className="text-xl font-semibold tracking-[-0.015em] text-slate-100">The season, measured</h2><p className="mt-1 max-w-xl text-[13px] leading-5 text-slate-400">{mode === "cumulative" ? "Season-to-date results at each game date." : "Each date’s games only; small samples swing sharply."} {group === "coverage" ? "Coverage should match each interval’s stated percentage." : config.percent ? "Higher is better." : "Lower is better, in points."}</p></div>
            <Segmented size="sm" label="Trend window" value={mode} onChange={(key) => { setMode(key); setActive(null); }} options={[["cumulative", "Season to date"], ["daily", "By day"]]} />
        </div>
        <div role="group" aria-label="Metric group" className="mt-5 flex flex-wrap gap-2">{Object.entries(GROUPS).map(([key, value]) => <button key={key} type="button" aria-pressed={group === key} onClick={() => { setGroup(key); setActive(null); }} className="chip">{value.label}</button>)}</div>
        <div className="mt-6 flex min-h-14 flex-wrap items-start justify-between gap-4">
            <div><p className="text-[15px] font-semibold tabular-nums text-slate-100">{current ? formatDate(current.date) : "No results yet"}</p><p className="text-[12px] text-slate-500">{current?.games || 0} evaluated games</p></div>
            <div className="flex flex-wrap gap-x-5 gap-y-2">{config.series.map(([key, label], i) => <div key={key} className="min-w-[4.5rem]"><p className="flex items-center gap-1.5 text-[12px] text-slate-400"><i className="h-2 w-2 rounded-full" style={{ background: COLORS[i] }} />{label}</p><p className="mt-0.5 text-[17px] font-semibold tabular-nums text-slate-100">{display(current?.[key])}</p></div>)}</div>
        </div>
        <div ref={container} className="mt-3" tabIndex={0} role="group" aria-label="Season trend chart. Use left and right arrows to inspect dates." onKeyDown={(event) => {
            if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key) || !rows.length) return;
            event.preventDefault();
            setActive(event.key === "Home" ? 0 : event.key === "End" ? rows.length - 1 : Math.max(0, Math.min(rows.length - 1, (active ?? rows.length - 1) + (event.key === "ArrowRight" ? 1 : -1))));
        }}>
            <svg viewBox={`0 0 ${width} ${height}`} className="block w-full touch-pan-y overflow-visible" role="img" aria-label={`${config.label} throughout the season`} onPointerMove={rows.length ? inspect : undefined} onPointerLeave={() => setActive(null)}>
                {[0, 1, 2, 3, 4].map((tick) => { const value = ceiling * tick / 4; return <g key={tick}><line x1={left} x2={right} y1={y(value)} y2={y(value)} stroke="white" strokeOpacity={tick === 0 ? 0.14 : 0.06} /><text x={left - 10} y={y(value) + 3.5} textAnchor="end" fontSize="11" fill="var(--color-slate-500)">{config.percent ? `${Math.round(value * 100)}%` : value.toFixed(0)}</text></g>; })}
                {config.series.map(([key], i) => {
                    let started = false;
                    const path = rows.map((row) => { if (!Number.isFinite(row[key])) { started = false; return ""; } const part = `${started ? "L" : "M"}${x(row)},${y(row[key])}`; started = true; return part; }).join(" ");
                    return <g key={`${group}-${mode}-${key}`}><path d={path} fill="none" stroke={COLORS[i]} strokeWidth={i === 0 ? 2.25 : 1.75} strokeOpacity={i === 0 ? 1 : 0.85} strokeLinejoin="round" strokeLinecap="round" {...(i === 0 ? { pathLength: 1, strokeDasharray: 1, style: { animation: "draw-line 900ms var(--ease-arrive) both" } } : { strokeDasharray: ["", "6 4", "2 4", "8 3 2 3"][i], style: { animation: `fade-in 500ms var(--ease-out) ${200 + i * 80}ms both` } })} />{current && Number.isFinite(current[key]) && <circle cx={x(current)} cy={y(current[key])} r="4" fill={COLORS[i]} stroke="var(--color-surface)" strokeWidth="2" />}</g>;
                })}
                {current && <line x1={x(current)} x2={x(current)} y1={top} y2={bottom} stroke="white" strokeOpacity=".18" />}
                {rows.length > 0 && <><text x={left} y={height - 8} fontSize="11" fill="var(--color-slate-500)">{formatDate(rows[0].date)}</text>{rows.length > 1 && <text x={right} y={height - 8} textAnchor="end" fontSize="11" fill="var(--color-slate-500)">{formatDate(rows[rows.length - 1].date)}</text>}</>}
                {rows.length === 0 && <text x={width / 2} y="120" textAnchor="middle" fontSize="13" fill="var(--color-slate-400)">Trends appear as scored forecasts accumulate</text>}
            </svg>
        </div>
        <Disclosure summary="View chart data" className="mt-4" contentClassName="mt-3 max-h-72 overflow-auto">
            <table className="data-table data-table-compact text-[13px]"><thead><tr><th>Date</th>{config.series.map(([key, label]) => <th key={key} className="num">{label}</th>)}</tr></thead><tbody>{rows.map((row) => <tr key={row.date}><td className="whitespace-nowrap muted">{formatDate(row.date)}</td>{config.series.map(([key]) => <td key={key} className="num">{display(row[key])}</td>)}</tr>)}</tbody></table>
        </Disclosure>
    </section>;
}
