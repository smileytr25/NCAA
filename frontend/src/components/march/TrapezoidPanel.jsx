import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BookmarkCheck, BookmarkPlus, ChevronRight } from "lucide-react";
import { DataState, Metric, SearchField, Select, StatGrid, TeamMark } from "../ui";
import { DEFAULT_TRAPEZOID, trapezoidOutline, trapezoidPosition, trapezoidStudyQuestion } from "../../lib/trapezoid";
import { teamEntry } from "../../lib/marchNotebook";

const colors = { inside: "var(--color-accent)", near: "var(--color-chart-1)", outside: "var(--color-slate-500)" };
const ticks = (min, max, step) => Array.from({ length: Math.max(0, Math.floor(max / step) - Math.ceil(min / step) + 1) }, (_, i) => (Math.ceil(min / step) + i) * step);

function Scatter({ points, allPoints, config, current, select }) {
    const container = useRef(null);
    const [width, setWidth] = useState(720);
    const clipId = useId();
    useEffect(() => {
        const observer = new ResizeObserver(([entry]) => setWidth(Math.max(290, entry.contentRect.width)));
        observer.observe(container.current);
        return () => observer.disconnect();
    }, []);
    const height = width < 450 ? 340 : 450;
    const left = 47, right = width - 18, top = 24, bottom = height - 49;
    const yMin = Math.floor(Math.min(0, ...points.map((point) => point.net_rating)) / 10) * 10;
    const yMax = Math.ceil(Math.max(41, ...allPoints.map((point) => point.net_rating)) / 5) * 5;
    const outline = trapezoidOutline(config, yMax);
    const xMin = Math.floor(Math.min(...allPoints.map((point) => point.tempo), outline[3][0]) / 2) * 2 - 1;
    const xMax = Math.ceil(Math.max(...allPoints.map((point) => point.tempo), outline[2][0]) / 2) * 2 + 1;
    const x = (value) => left + (value - xMin) / (xMax - xMin) * (right - left);
    const y = (value) => bottom - (value - yMin) / (yMax - yMin) * (bottom - top);
    const changeSelection = (event) => {
        if (!points.length || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const index = points.findIndex((point) => point.team === current?.team);
        const next = event.key === "Home" ? 0 : event.key === "End" ? points.length - 1 : Math.max(0, Math.min(points.length - 1, index + (["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : -1)));
        select(points[next].team);
    };
    return <div ref={container} className="card min-w-0 p-1.5 sm:p-3" tabIndex={0} role="group" aria-label="Efficiency versus tempo chart. Arrow keys select teams; Home and End jump to the first and last team." onKeyDown={changeSelection}>
        <svg viewBox={`0 0 ${width} ${height}`} className="block w-full" role="img" aria-label={`Trapezoid of Excellence study chart with ${points.length} teams. Horizontal axis adjusted tempo; vertical axis adjusted efficiency margin.`}>
            <defs><clipPath id={clipId}><rect x={left} y={top} width={right - left} height={bottom - top} /></clipPath></defs>
            {ticks(yMin, yMax, 10).map((value) => <g key={`y${value}`}><line x1={left} x2={right} y1={y(value)} y2={y(value)} stroke="white" strokeOpacity="0.07" /><text x={left - 9} y={y(value) + 4} textAnchor="end" fill="var(--color-slate-400)" fontSize="10">{value > 0 ? `+${value}` : value}</text></g>)}
            {ticks(xMin, xMax, width < 450 ? 4 : 2).map((value) => <g key={`x${value}`}><line y1={top} y2={bottom} x1={x(value)} x2={x(value)} stroke="white" strokeOpacity="0.035" /><text x={x(value)} y={bottom + 18} textAnchor="middle" fill="var(--color-slate-400)" fontSize="10">{value}</text></g>)}
            <g clipPath={`url(#${clipId})`}>
                <polygon points={outline.map(([tempo, net]) => `${x(tempo)},${y(net)}`).join(" ")} fill="var(--color-accent)" fillOpacity="0.08" stroke="var(--color-accent)" strokeWidth="1.5" strokeLinejoin="round" />
                <line x1={left} x2={right} y1={y(config.floor)} y2={y(config.floor)} stroke="var(--color-accent)" strokeOpacity="0.25" strokeDasharray="3 5" />
                {points.filter((point) => point.team !== current?.team).map((point) => {
                    const position = trapezoidPosition(point, config);
                    return <g key={point.team} onPointerEnter={() => select(point.team)} onClick={() => select(point.team)} className="cursor-pointer"><title>{`${point.team}: ${point.tempo.toFixed(1)} tempo, ${point.net_rating >= 0 ? "+" : ""}${point.net_rating.toFixed(1)} margin. ${position.label}.`}</title><circle cx={x(point.tempo)} cy={y(point.net_rating)} r={position.status === "outside" ? 3 : 4.5} fill={colors[position.status]} fillOpacity={position.status === "outside" ? .45 : .85} stroke="var(--color-canvas)" strokeWidth={.6} /></g>;
                })}
                {current && <g pointerEvents="none"><circle cx={x(current.tempo)} cy={y(current.net_rating)} r="10" fill="none" stroke="var(--color-accent)" strokeWidth="1.5" /><circle cx={x(current.tempo)} cy={y(current.net_rating)} r="5" fill={colors[trapezoidPosition(current, config).status]} stroke="var(--color-surface)" strokeWidth="2" /></g>}
            </g>
            {current && <text x={x(current.tempo) + (x(current.tempo) > width * .6 ? -12 : 12)} y={Math.max(top + 10, y(current.net_rating) - 11)} textAnchor={x(current.tempo) > width * .6 ? "end" : "start"} fontSize="11" fontWeight="600" fill="var(--color-slate-100)" stroke="var(--color-surface)" strokeWidth="4" paintOrder="stroke">{current.team}</text>}
            <text x={(left + right) / 2} y={height - 9} textAnchor="middle" fontSize="11" fill="var(--color-slate-400)">Adjusted tempo · possessions / 40 min</text>
            <text x="12" y={(top + bottom) / 2} transform={`rotate(-90 12 ${(top + bottom) / 2})`} textAnchor="middle" fontSize="10" fill="var(--color-slate-400)">Adj. margin · points / 100 possessions</text>
        </svg>
    </div>;
}

export default function TrapezoidPanel({ data, config, setConfig, initialTeam, entries, onSave, onFilm }) {
    const points = data.trapezoid?.points || [];
    const [scope, setScope] = useState("100");
    const [conference, setConference] = useState("");
    const [search, setSearch] = useState("");
    const [selected, setSelected] = useState(initialTeam || "");
    const positions = new Map(points.map((point) => [point.team, trapezoidPosition(point, config)]));
    const visible = points.filter((point) => (scope === "all" || scope === "100" && Number.isFinite(point.kenpom_rank) && point.kenpom_rank <= 100 || scope === "region" && positions.get(point.team).status !== "outside") && (!conference || point.conference === conference) && point.team.toLowerCase().includes(search.toLowerCase()));
    const current = visible.find((point) => point.team === selected) || visible[0];
    const position = current && positions.get(current.team);
    const inside = points.filter((point) => positions.get(point.team).status === "inside").length;
    const near = points.filter((point) => positions.get(point.team).status === "near").length;
    const custom = Object.keys(DEFAULT_TRAPEZOID).some((key) => config[key] !== DEFAULT_TRAPEZOID[key]);
    const question = current && trapezoidStudyQuestion(current, position, config);
    const tracked = Boolean(current && entries[`team:${current.team}`]);
    return <section aria-labelledby="trapezoid-title">
        <h2 id="trapezoid-title" className="mb-6 text-2xl font-semibold tracking-[-0.02em] text-slate-100">The Trapezoid of Excellence</h2>
        <DataState empty={!points.length ? "No same-season KenPom snapshot with both adjusted tempo and efficiency is available at this date." : null}>
            <StatGrid className="mb-2 grid-cols-2 sm:max-w-md">{[[inside, "Inside the envelope"], [near, "Within 2 points below"]].map(([count, label]) => <Metric key={label} label={label} value={count} />)}</StatGrid>
            <p className="mb-6 text-[12px] text-slate-500">National snapshot · {points.length} teams with complete metrics</p>
            <div className="card mb-4 p-4 sm:p-5">
                <div className="grid gap-6 sm:grid-cols-3">{[["floor", "Efficiency floor", 18, 30], ["slow", "Lower tempo corner", 60, 67], ["fast", "Upper tempo corner", 68, 76]].map(([key, label, min, max]) => <label key={key} className="text-[13px] text-slate-400"><span className="mb-2 flex justify-between gap-2">{label}<strong className="font-semibold tabular-nums text-slate-100">{config[key].toFixed(1)}</strong></span><input type="range" aria-label={label} min={min} max={max} step="0.5" value={config[key]} onChange={(event) => setConfig({ ...config, [key]: Number(event.target.value) })} className="w-full" /></label>)}</div>
                <div className="mt-4 flex flex-wrap items-center gap-3"><button type="button" onClick={() => setConfig({ ...DEFAULT_TRAPEZOID })} disabled={!custom} className="btn btn-secondary btn-sm">Reset to reference</button><p className="text-[12px] leading-5 text-slate-500">Changing the outline changes this study classification and its badges. It does not change rankings, game order, or model probabilities.</p></div>
            </div>
            <div className="mb-4 flex flex-wrap gap-2"><SearchField size="sm" aria-label="Search trapezoid teams" value={search} onChange={setSearch} placeholder="Find your team" className="min-w-0 flex-1 sm:max-w-xs" /><Select size="sm" aria-label="Trapezoid team coverage" value={scope} onChange={(event) => setScope(event.target.value)}><option value="100">KenPom top 100</option><option value="all">All D-I teams</option><option value="region">Inside and near</option></Select><Select size="sm" aria-label="Trapezoid conference" value={conference} onChange={(event) => setConference(event.target.value)}><option value="">All conferences</option>{[...new Set(points.map((point) => point.conference))].sort().map((name) => <option key={name}>{name}</option>)}</Select></div>
            <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_20rem]">
                <div className="min-w-0">
                    <Scatter points={visible} allPoints={points} config={config} current={current} select={setSelected} />
                    <div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-[12px] text-slate-400">{Object.entries(colors).map(([status, color]) => <span key={status} className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-full" style={{ background: color }} />{status === "inside" ? "Inside" : status === "near" ? "Near (≤2 points below)" : "Outside"}</span>)}<span className="tabular-nums text-slate-500">{visible.length} / {points.length} teams shown</span></div>
                    <p className="mt-1.5 text-[12px] leading-5 text-slate-500">Point to or select a dot, choose a team, or use the arrow keys on the chart. Filters change which teams show; the reference rule stays fixed.</p>
                </div>
                <aside className="card p-5">
                    <Select id="trapezoid-team" aria-label="Team" size="sm" value={current?.team || ""} onChange={(event) => setSelected(event.target.value)} wrapClassName="mb-5 w-full">{!visible.length && <option value="">No matching teams</option>}{visible.map((point) => <option key={point.team}>{point.team}</option>)}</Select>
                    {current ? <div key={current.team} style={{ animation: "fade-rise 280ms var(--ease-arrive) both" }}>
                        <div className="flex items-center gap-3"><TeamMark name={current.team} src={current.logo_url} size="h-11 w-11" /><div className="min-w-0"><h3 className="truncate text-[17px] font-semibold text-slate-100">{current.team}</h3><p className="text-[13px] text-slate-500">{current.conference} · KP #{current.kenpom_rank}</p></div></div>
                        <p className="mt-4 text-[13px] font-semibold" style={{ color: colors[position.status] }}>{position.label}</p>
                        <dl className="stat-grid my-4 grid-cols-2 !bg-canvas"><div className="px-3.5 py-3"><dt className="stat-label">Adj. margin</dt><dd className="mt-1 text-xl font-semibold tabular-nums text-slate-100">{current.net_rating > 0 ? "+" : ""}{current.net_rating.toFixed(1)}</dd></div><div className="px-3.5 py-3"><dt className="stat-label">Adj. tempo</dt><dd className="mt-1 text-xl font-semibold tabular-nums text-slate-100">{current.tempo.toFixed(1)}</dd></div></dl>
                        <p className="text-[14px] leading-6 text-slate-300">{current.tempo < config.slow || current.tempo > config.fast ? "Extrapolated study boundary at this pace" : "Study boundary at this pace"} is +{position.required.toFixed(1)}. {position.gap >= 0 ? `${position.gap.toFixed(1)} points above it.` : `${Math.abs(position.gap).toFixed(1)} points below it.`}</p>
                        <p className="mt-2 text-[12px] leading-5 text-slate-500">{current.wins}–{current.losses} overall · {current.sample_games} stored box-score games. {current.sample_games < 5 ? "Small sample: keep testing the profile." : "Use the matchup and rotation evidence alongside this snapshot."}</p>
                        <div className="mt-5 flex flex-wrap items-center gap-1.5"><button type="button" onClick={() => onSave(teamEntry({ ...current, question }))} aria-pressed={tracked} className={`btn btn-secondary btn-sm ${tracked ? "text-accent" : ""}`}>{tracked ? <BookmarkCheck aria-hidden="true" size={15} strokeWidth={2} /> : <BookmarkPlus aria-hidden="true" size={15} strokeWidth={2} />}{tracked ? "In notebook" : "Track this team"}</button><button type="button" onClick={() => onFilm(current.team)} className="btn btn-accent-ghost btn-sm gap-0.5 pr-2">Study games<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></button><Link to={`/teams/${encodeURIComponent(current.team)}/analytics`} className="btn btn-ghost btn-sm px-2.5">Analytics</Link></div>
                    </div> : <p className="text-sm leading-6 text-slate-400">No teams match these filters. Clear the search or change the coverage.</p>}
                </aside>
            </div>
        </DataState>
    </section>;
}
