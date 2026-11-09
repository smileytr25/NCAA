import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { DataState, TeamMark } from "../ui";
import { formatDate } from "../../lib/api";
import { DEFAULT_TRAPEZOID, trapezoidOutline, trapezoidPosition, trapezoidStudyQuestion } from "../../lib/trapezoid";
import { teamEntry } from "../../lib/marchNotebook";
import EvidenceBrief from "./EvidenceBrief";

const colors = { inside: "var(--color-accent)", near: "var(--color-chart-1)", outside: "var(--color-slate-500)" };
const field = "rounded-lg border border-white/15 bg-canvas px-3 py-2.5 text-xs text-slate-200";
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
    return <div ref={container} className="min-w-0 rounded-xl border border-white/10 bg-canvas/50 p-1 sm:p-2" tabIndex={0} role="group" aria-label="Efficiency versus tempo chart. Arrow keys select teams; Home and End jump to the first and last team." onKeyDown={changeSelection}>
        <svg viewBox={`0 0 ${width} ${height}`} className="block w-full" role="img" aria-label={`Trapezoid of Excellence study chart with ${points.length} teams. Horizontal axis adjusted tempo; vertical axis adjusted efficiency margin.`}>
            <defs><clipPath id={clipId}><rect x={left} y={top} width={right - left} height={bottom - top} /></clipPath></defs>
            {ticks(yMin, yMax, 10).map((value) => <g key={`y${value}`}><line x1={left} x2={right} y1={y(value)} y2={y(value)} stroke="currentColor" className="text-white/10" /><text x={left - 9} y={y(value) + 4} textAnchor="end" fill="var(--color-slate-400)" fontSize="10">{value > 0 ? `+${value}` : value}</text></g>)}
            {ticks(xMin, xMax, width < 450 ? 4 : 2).map((value) => <g key={`x${value}`}><line y1={top} y2={bottom} x1={x(value)} x2={x(value)} stroke="currentColor" className="text-white/5" /><text x={x(value)} y={bottom + 18} textAnchor="middle" fill="var(--color-slate-400)" fontSize="10">{value}</text></g>)}
            <g clipPath={`url(#${clipId})`}>
                <polygon points={outline.map(([tempo, net]) => `${x(tempo)},${y(net)}`).join(" ")} fill="var(--color-accent)" fillOpacity="0.09" stroke="var(--color-accent)" strokeWidth="1.7" />
                <line x1={left} x2={right} y1={y(config.floor)} y2={y(config.floor)} stroke="var(--color-accent)" strokeOpacity="0.25" strokeDasharray="3 5" />
                {points.filter((point) => point.team !== current?.team).map((point) => {
                    const position = trapezoidPosition(point, config);
                    return <g key={point.team} onPointerEnter={() => select(point.team)} onClick={() => select(point.team)} className="cursor-pointer"><title>{`${point.team}: ${point.tempo.toFixed(1)} tempo, ${point.net_rating >= 0 ? "+" : ""}${point.net_rating.toFixed(1)} margin. ${position.label}.`}</title><circle cx={x(point.tempo)} cy={y(point.net_rating)} r={point.on_radar ? 5 : position.status === "outside" ? 3 : 4.5} fill={colors[position.status]} fillOpacity={position.status === "outside" ? .45 : .85} stroke={point.on_radar ? "var(--color-chart-2)" : "var(--color-canvas)"} strokeWidth={point.on_radar ? 2 : .6} /></g>;
                })}
                {current && <g pointerEvents="none"><circle cx={x(current.tempo)} cy={y(current.net_rating)} r="10" fill="none" stroke="var(--color-accent)" strokeWidth="1.5" /><circle cx={x(current.tempo)} cy={y(current.net_rating)} r="5" fill={colors[trapezoidPosition(current, config).status]} stroke="var(--color-canvas)" strokeWidth="2" /></g>}
            </g>
            {current && <text x={x(current.tempo) + (x(current.tempo) > width * .6 ? -12 : 12)} y={Math.max(top + 10, y(current.net_rating) - 11)} textAnchor={x(current.tempo) > width * .6 ? "end" : "start"} fontSize="11" fontWeight="600" fill="var(--color-slate-100)" stroke="var(--color-canvas)" strokeWidth="3" paintOrder="stroke">{current.team}</text>}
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
    const visible = points.filter((point) => (scope === "all" || scope === "radar" && point.on_radar || scope === "100" && Number.isFinite(point.kenpom_rank) && point.kenpom_rank <= 100 || scope === "region" && positions.get(point.team).status !== "outside") && (!conference || point.conference === conference) && point.team.toLowerCase().includes(search.toLowerCase()));
    const nearestRadar = [...visible].filter((point) => point.on_radar).sort((a, b) => Math.abs(positions.get(a.team).gap) - Math.abs(positions.get(b.team).gap))[0];
    const current = visible.find((point) => point.team === selected) || nearestRadar || visible[0];
    const position = current && positions.get(current.team);
    const currentBrief = current && data.radar?.find((team) => team.team === current.team)?.brief;
    const inside = points.filter((point) => positions.get(point.team).status === "inside").length;
    const near = points.filter((point) => positions.get(point.team).status === "near").length;
    const radar = points.filter((point) => point.on_radar && positions.get(point.team).status !== "outside").length;
    const custom = Object.keys(DEFAULT_TRAPEZOID).some((key) => config[key] !== DEFAULT_TRAPEZOID[key]);
    const question = current && trapezoidStudyQuestion(current, position, config);
    return <section aria-labelledby="trapezoid-title">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4"><div><p className="mb-2 text-[10px] uppercase tracking-[0.2em] text-accent">A lens for the long run</p><h2 id="trapezoid-title" className="text-2xl font-semibold tracking-tight text-white">The Trapezoid of Excellence.</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">Ryan Hammer’s idea: put adjusted efficiency and pace on one map. Use the upper middle to study title profiles, then use film to test whether their strengths travel.</p></div><span className="rounded-lg border border-accent/25 bg-accent/5 px-3 py-2 text-[10px] font-semibold uppercase tracking-wider text-accent">{custom ? "Custom study envelope" : "Courtside reconstruction"}</span></div>
        <p className="mb-5 text-xs leading-6 text-slate-500">KenPom snapshot {data.kenpom_date ? formatDate(data.kenpom_date) : "unavailable"} · {data.season} · Early-season placements may include preseason information. Margin means AdjO minus AdjD, in points per 100 possessions.</p>
        <DataState empty={!points.length ? "No same-season KenPom snapshot with both adjusted tempo and efficiency is available at this date." : null}>
            <p className="mb-2 text-[10px] uppercase tracking-wider text-slate-500">National snapshot · {points.length} teams with complete metrics</p>
            <div className="mb-5 grid grid-cols-3 gap-3">{[[inside, "Inside the envelope"], [near, "Within 2 points below"], [radar, "Radar leads in / near"]].map(([count, label]) => <div key={label} className="rounded-xl border border-white/10 bg-surface p-3 sm:p-4"><p className="text-2xl font-semibold tabular-nums text-white">{count}</p><p className="mt-1 text-[9px] uppercase tracking-wide text-slate-400 sm:text-[10px]">{label}</p></div>)}</div>
            <div className="mb-4 flex flex-wrap gap-3"><input aria-label="Search trapezoid teams" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Find your team…" className={`${field} min-w-0 flex-1 sm:max-w-xs`} /><select aria-label="Trapezoid team coverage" value={scope} onChange={(event) => setScope(event.target.value)} className={field}><option value="100">KenPom Top 100</option><option value="all">All D-I teams</option><option value="radar">Radar teams only</option><option value="region">Inside & near</option></select><select aria-label="Trapezoid conference" value={conference} onChange={(event) => setConference(event.target.value)} className={field}><option value="">All conferences</option>{[...new Set(points.map((point) => point.conference))].sort().map((name) => <option key={name}>{name}</option>)}</select></div>
            <div className="grid items-start gap-5 xl:grid-cols-[1fr_19rem]"><div className="min-w-0"><Scatter points={visible} allPoints={points} config={config} current={current} select={setSelected} /><div className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-[10px] text-slate-400">{Object.entries(colors).map(([status, color]) => <span key={status} className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-full" style={{ background: color }} />{status === "inside" ? "Inside" : status === "near" ? "Near (≤2 points below)" : "Outside"}</span>)}<span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full border-2 border-chart-2" />Radar lead</span><span>{visible.length} / {points.length} teams shown</span></div><p className="mt-2 text-[10px] leading-5 text-slate-500">Point to or click a dot, select a team below, or use arrow keys on the chart. Filters change the displayed teams; the reference rule stays fixed.</p></div>
                <aside className="rounded-2xl border border-white/10 bg-surface p-5"><label className="mb-3 block text-[10px] uppercase tracking-widest text-slate-500" htmlFor="trapezoid-team">Inspect a team</label><select id="trapezoid-team" value={current?.team || ""} onChange={(event) => setSelected(event.target.value)} className={`${field} mb-5 w-full`}>{!visible.length && <option value="">No matching teams</option>}{visible.map((point) => <option key={point.team}>{point.team}</option>)}</select>
                    {current ? <><div className="flex items-center gap-3"><TeamMark name={current.team} src={current.logo_url} size="h-11 w-11" /><div><h3 className="font-semibold text-white">{current.team}</h3><p className="mt-1 text-xs text-slate-500">{current.conference} · KP #{current.kenpom_rank}</p></div></div><p className="mt-4 text-xs font-semibold" style={{ color: colors[position.status] }}>{position.label}</p><div className="my-4 grid grid-cols-2 gap-3 border-y border-white/10 py-4"><div><p className="text-[10px] text-slate-500">Adj. margin</p><p className="mt-1 text-xl font-semibold tabular-nums text-white">{current.net_rating > 0 ? "+" : ""}{current.net_rating.toFixed(1)}</p></div><div><p className="text-[10px] text-slate-500">Adj. tempo</p><p className="mt-1 text-xl font-semibold tabular-nums text-white">{current.tempo.toFixed(1)}</p></div></div><p className="text-xs leading-6 text-slate-300">At this pace, the study boundary is +{position.required.toFixed(1)}. {position.gap >= 0 ? `${position.gap.toFixed(1)} points above it.` : `${Math.abs(position.gap).toFixed(1)} points below it.`}</p><p className="mt-3 text-[10px] leading-5 text-slate-500">{current.wins}–{current.losses} overall · {current.sample_games} stored box-score games. {current.sample_games < 5 ? "Small sample: keep testing the profile." : "Use the matchup and rotation evidence alongside this snapshot."}</p>{currentBrief && <details className="mt-4 border-t border-white/10 pt-3"><summary className="cursor-pointer text-xs font-semibold text-accent">Open this team’s evidence brief</summary><div className="mt-4"><EvidenceBrief brief={currentBrief} /></div></details>}<div className="mt-4 flex flex-wrap gap-2"><button type="button" onClick={() => onSave(teamEntry({ ...current, question }))} aria-pressed={Boolean(entries[`team:${current.team}`])} className="rounded-lg border border-accent/30 px-3 py-2 text-xs font-semibold text-accent">{entries[`team:${current.team}`] ? "✓ In notebook" : "＋ Track this team"}</button><button type="button" onClick={() => onFilm(current.team)} className="px-1 py-2 text-xs text-slate-300 hover:text-accent">Study games →</button><Link to={`/teams/${encodeURIComponent(current.team)}/analytics`} className="py-2 text-xs text-slate-400 hover:text-accent">Team analytics ↗</Link></div></> : <p className="text-sm leading-6 text-slate-400">No teams match these filters. Clear the search or change the coverage.</p>}
                </aside>
            </div>
            <details className="mt-6 rounded-xl border border-white/10 bg-surface p-4"><summary className="cursor-pointer text-xs font-semibold text-accent">Adjust the study boundary {custom ? "· custom settings" : "· approximate 2025 reference"}</summary><div className="mt-5 grid gap-5 sm:grid-cols-3">{[["floor", "Efficiency floor", 18, 30], ["slow", "Lower tempo corner", 60, 67], ["fast", "Upper tempo corner", 68, 76]].map(([key, label, min, max]) => <label key={key} className="text-xs text-slate-400"><span className="mb-2 flex justify-between gap-2">{label}<strong className="font-semibold tabular-nums text-white">{config[key].toFixed(1)}</strong></span><input type="range" aria-label={label} min={min} max={max} step="0.5" value={config[key]} onChange={(event) => setConfig({ ...config, [key]: Number(event.target.value) })} className="w-full accent-accent" /></label>)}</div><button type="button" onClick={() => setConfig({ ...DEFAULT_TRAPEZOID })} className="mt-4 text-xs font-semibold text-accent underline underline-offset-4">Reset to reference</button><p className="mt-3 text-[10px] leading-5 text-slate-500">Changing the outline changes this study classification and its badges. It does not change rankings, radar eligibility, game order, or model probabilities.</p></details>
        </DataState>
        <details className="mt-6 border-t border-white/10 pt-5 text-xs leading-6 text-slate-400"><summary className="cursor-pointer text-slate-300">Research, reference coordinates & how to use it</summary><div className="mt-4 grid gap-4 sm:grid-cols-2"><p>The concept is credited to Ryan Hammer. We inspected his published 2025 chart and reconstructed a rounded reference: bottom corners (62, +25) and (70, +25); near +41, sides reach roughly 59.5 and 72.5. This is our approximation of that image, not his official current outline or a universal published formula.</p><p>The required margin is floor + 6.4 × max(0, lower corner − tempo, tempo − upper corner). Side lines continue upward; there is no maximum allowed efficiency. “Near” is our study band of up to 2 points below the same-pace boundary. Filtering never recomputes these coordinates.</p><p>Use this as a title-profile lens while keeping radar teams in your upset research. An average tempo does not prove a team can play multiple styles. Test that on film. This chart supplies no calibrated championship probability or automatic bracket pick.</p><p>Early-season KenPom ratings can retain preseason expectations. Injuries, matchup fit, draw, and tournament eligibility need separate study. Read small differences at the edge as a prompt for more film.</p></div><div className="mt-4 flex flex-wrap gap-4 text-accent"><a href="https://linktr.ee/Ryanhammer9" target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">Ryan Hammer · original creator ↗</a><a href="https://lacrosseculturedaily.com/wp-content/uploads/2025/04/Hammers-Trapezoid-.jpeg" target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">Published 2025 reference chart ↗</a><a href="https://podscan.fm/podcasts/the-swish-podcast/episodes/episode-168-ryan-hammer-interview" target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">Creator interview ↗</a></div></details>
    </section>;
}
