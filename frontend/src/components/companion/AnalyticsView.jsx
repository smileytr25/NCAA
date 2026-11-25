import { useState } from "react";

/*
 * The Analytics tab: one continuous report of charts, stat tiles and tables,
 * built from the analytics store. A metric drawn in a chart or table is not
 * repeated as a sentence; the sentences left are the ones no visual covers.
 *
 * Team colors are fixed per side (away blue, home orange: dataviz categorical
 * slots 1 and 2, dark steps, validated for CVD separation and contrast), and
 * every mark is also labeled, so identity never rests on color alone.
 */

const AWAY = "var(--viz-away)";
const HOME = "var(--viz-home)";
const INK = "var(--color-slate-100)";
const MUTED = "var(--color-slate-500)";
const GRID = "var(--color-line)";

const one = (value) => (value == null ? "—" : Number(value).toFixed(1));
const two = (value) => (value == null ? "—" : Number(value).toFixed(2));
const whole = (value) => (value == null ? "—" : String(Math.round(Number(value))));
const signed = (value) => (value == null ? "—" : `${value > 0 ? "+" : ""}${Math.round(value)}`);
const signedOne = (value) => (value == null ? "—" : `${value > 0 ? "+" : ""}${Number(value).toFixed(1)}`);
const split = (made, attempts) => (made == null || attempts == null ? "—" : `${made}-${attempts}`);
const pct = (value) => (value == null ? "—" : `${Number(value).toFixed(1)}%`);

const SUFFIX = /^(jr\.?|sr\.?|ii|iii|iv|v)$/i;
/** "Paul McNeil, Jr." -> "McNeil": lineup rows and chart labels need short names. */
function lastName(name) {
    const parts = String(name).replaceAll(",", "").split(/\s+/).filter((part) => part && !SUFFIX.test(part));
    return parts.at(-1) || name;
}

/** Evenly spaced round ticks covering [lo, hi] (about 4-6 of them). */
function niceTicks(lo, hi) {
    const step = [1, 2, 5, 10, 20, 25, 50].find((size) => (hi - lo) / size <= 6) || 100;
    const first = Math.floor(lo / step) * step, last = Math.ceil(hi / step) * step;
    return Array.from({ length: Math.round((last - first) / step) + 1 }, (_, index) => first + index * step);
}

// ------------------------------------------------------------------ building blocks

function Chapter({ title, children }) {
    return <section className="border-t border-line pt-5" data-chapter={title}>
        <h3 className="text-[16px] font-semibold tracking-[-0.01em] text-slate-100">{title}</h3>
        <div className="mt-3 space-y-4">{children}</div>
    </section>;
}

function Figure({ title, note, children }) {
    return <figure>
        {title && <figcaption className="mb-1.5 text-[12.5px] font-medium text-slate-300">{title}</figcaption>}
        {children}
        {note && <p className="mt-1.5 text-[11.5px] leading-4 text-slate-500">{note}</p>}
    </figure>;
}

function Tiles({ items }) {
    const shown = items.filter((item) => item && item.value != null);
    if (!shown.length) return null;
    return <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {shown.map((item) => <div key={item.label} className="rounded-lg bg-canvas/60 px-3 py-2.5 ring-1 ring-line">
            <dt className="text-[11.5px] text-slate-500">{item.label}</dt>
            <dd className="mt-0.5 text-[16px] font-semibold tabular-nums text-slate-100">{item.value}</dd>
            {item.sub && <dd className="text-[11.5px] leading-4 text-slate-400">{item.sub}</dd>}
        </div>)}
    </dl>;
}

function Legend({ away, home }) {
    return <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-slate-300" aria-hidden="true">
        {[[away, AWAY], [home, HOME]].map(([team, color]) => <span key={team} className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: color }} />{team}</span>)}
    </div>;
}

function Table({ caption, head, rows, wrapFirst = false }) {
    if (!rows.length) return null;
    return <div className="overflow-x-auto rounded-lg ring-1 ring-line">
        <table className="data-table data-table-compact text-[12px] [&_td]:h-8 [&_td]:px-2 [&_th]:px-2">
            <caption className="sr-only">{caption}</caption>
            <thead><tr>{head.map(([label, numeric], index) => <th key={index} scope="col" className={numeric ? "num" : ""}>{label}</th>)}</tr></thead>
            <tbody>{rows.map((cells, index) => <tr key={index}>{cells.map((cell, at) => <td key={at} className={at === 0 ? `text-slate-200 ${wrapFirst ? "min-w-[9rem] whitespace-normal leading-4" : "whitespace-nowrap"}` : "num whitespace-nowrap"}>{cell}</td>)}</tr>)}</tbody>
        </table>
    </div>;
}

/** Sentences no chart or table covers. "Name: detail" lines get a bold lead-in. */
function Notes({ metrics }) {
    if (!metrics.length) return null;
    return <ul className="divide-y divide-line">
        {metrics.map((metric) => {
            const text = String(metric.text);
            const at = text.indexOf(": ");
            const lead = at > 0 && at < 48 ? text.slice(0, at) : null;
            return <li key={metric.id} className={`py-2 text-[13px] leading-5 ${metric.below_min_sample ? "text-slate-500" : "text-slate-300"}`}>
                {lead ? <><span className="font-medium text-slate-100">{lead}</span><span className="text-slate-500"> · </span>{text.slice(at + 2)}</> : text}
            </li>;
        })}
    </ul>;
}

// ------------------------------------------------------------------ charts

/**
 * One row per measure, a bar per team. Each row has its own scale (the
 * measures differ in units), so bars compare the two teams within a row only.
 */
function PairedBars({ rows, away, home, label, shared = false }) {
    const W = 640, left = 150, right = 170, rowH = 46, barH = 12;
    const span = W - left - right;
    // Shared: one scale for every row (same unit). Otherwise each row has its own.
    const sharedTop = Math.max(0.0001, ...rows.flatMap((row) => [Number(row.a) || 0, Number(row.h) || 0])) * 1.08;
    return <svg viewBox={`0 0 ${W} ${rows.length * rowH + 6}`} role="img" aria-label={label} className="w-full">
        {rows.map((row, index) => {
            const y0 = 6 + index * rowH;
            const top = shared ? sharedTop : Math.max(Number(row.a) || 0, Number(row.h) || 0, 0.0001) * 1.08;
            const better = row.better === "lower" ? (row.a < row.h ? "a" : row.h < row.a ? "h" : null)
                : row.better === "none" ? null : (row.a > row.h ? "a" : row.h > row.a ? "h" : null);
            return <g key={row.label}>
                <text x="0" y={y0 + 15} fontSize="13" fill={INK}>{row.label}</text>
                {row.sub && <text x="0" y={y0 + 31} fontSize="11" fill={MUTED}>{row.sub}</text>}
                {[["a", row.a, AWAY, away, row.aText], ["h", row.h, HOME, home, row.hText]].map(([side, value, color, team, text], at) => {
                    const y = y0 + 4 + at * (barH + 6);
                    const width = value == null ? 0 : Math.max(2, (Number(value) / top) * span);
                    return <g key={side}>
                        <title>{`${team}: ${text ?? value}`}</title>
                        <rect x={left} y={y} width={width} height={barH} rx="4" fill={color} />
                        <text x={left + width + 8} y={y + barH - 2} fontSize="12" fill={INK} fontWeight={better === side ? 600 : 400}>{text ?? value}</text>
                    </g>;
                })}
            </g>;
        })}
    </svg>;
}

/** Score margin over the game, runs shaded, period breaks dashed. */
function MarginChart({ store }) {
    const timeline = store.tables?.timeline;
    if (!timeline?.margin?.length) return null;
    const { away, home } = store.teams;
    const W = 640, H = 190, padL = 34, padR = 10, padY = 14;
    const total = timeline.game_seconds || 2400;
    const peak = Math.max(6, ...timeline.margin.map((point) => Math.abs(point.margin)));
    const step = peak > 12 ? 10 : 5;
    const x = (seconds) => padL + (seconds / total) * (W - padL - padR);
    const y = (margin) => H / 2 - (margin / peak) * (H / 2 - padY);
    const points = [[0, 0], ...timeline.margin.map((point) => [point.elapsed, point.margin]), [total, timeline.margin.at(-1).margin]];
    const path = points.map(([seconds, margin], index) => `${index ? "L" : "M"}${x(seconds).toFixed(1)},${y(margin).toFixed(1)}`).join(" ");
    const periods = [1200, ...Array.from({ length: Math.max(0, (timeline.periods || 2) - 2) }, (_, index) => 2400 + 300 * index)];
    const ticks = Array.from({ length: Math.floor(peak / step) * 2 + 1 }, (_, index) => (index - Math.floor(peak / step)) * step);
    const runs = timeline.events.filter((item) => item.kind === "run");
    const droughts = timeline.events.filter((item) => item.kind === "drought");
    return <Figure title={`Score margin · ${away} above the line, ${home} below`}
        note={[runs.length ? "Shaded: runs of 8-0 or more." : null, droughts.map((item) => item.label).join("; ")].filter(Boolean).join(" ")}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Score margin over the game, ${away} above the line and ${home} below`} className="w-full">
            {ticks.map((tick) => <g key={tick}>
                <line x1={padL} x2={W - padR} y1={y(tick)} y2={y(tick)} stroke={GRID} strokeWidth={tick === 0 ? 1.25 : 1} />
                <text x={padL - 6} y={y(tick) + 4} fontSize="11" textAnchor="end" fill={MUTED}>{tick > 0 ? `+${tick}` : tick}</text>
            </g>)}
            {runs.map((run, index) => <rect key={index} x={x(run.start)} y={padY} width={Math.max(2, x(run.end) - x(run.start))} height={H - 2 * padY}
                fill={run.team === away ? AWAY : HOME} fillOpacity="0.14"><title>{run.label || `${run.team} run`}</title></rect>)}
            {runs.filter((run) => x(run.end) - x(run.start) >= 26).map((run, index) => <text key={`label-${index}`} x={(x(run.start) + x(run.end)) / 2} y={padY + 10}
                fontSize="10.5" textAnchor="middle" fill={MUTED}>{`${run.points}-0`}</text>)}
            {periods.map((seconds) => <line key={seconds} x1={x(seconds)} x2={x(seconds)} y1={padY} y2={H - padY} stroke={MUTED} strokeDasharray="3 4" />)}
            <path d={path} fill="none" stroke={INK} strokeWidth="2" strokeLinejoin="round" />
        </svg>
    </Figure>;
}

/** Game pace against each team's KenPom tempo, on one axis. */
function TempoPlot({ metric, away, home }) {
    const value = metric?.value;
    if (!value?.tempo || value.pace == null) return null;
    const marks = [[away, value.tempo[away], AWAY], [home, value.tempo[home], HOME]].filter(([, tempo]) => tempo != null);
    const all = [value.pace, ...marks.map(([, tempo]) => tempo)];
    const ticks = niceTicks(Math.min(...all) - 1.5, Math.max(...all) + 1.5);
    const lo = ticks[0], hi = ticks.at(-1);
    const W = 640, padX = 24, axisY = 58;
    const x = (v) => padX + ((v - lo) / (hi - lo)) * (W - 2 * padX);
    return <Figure title="Possessions per 40 minutes: this game against each team's usual tempo"
        note={value.closer ? `The game played closer to ${value.closer}'s tempo.` : null}>
        <svg viewBox={`0 0 ${W} 112`} role="img" aria-label={`Game pace ${value.pace} against KenPom tempo`} className="w-full">
            <line x1={padX} x2={W - padX} y1={axisY} y2={axisY} stroke={GRID} />
            {ticks.map((tick) => <text key={tick} x={x(tick)} y={axisY + 18} fontSize="11" textAnchor="middle" fill={MUTED}>{tick}</text>)}
            {marks.map(([team, tempo, color], index) => <g key={team}>
                <title>{`${team} KenPom tempo ${tempo}`}</title>
                <circle cx={x(tempo)} cy={axisY} r="6" fill={color} />
                <text x={x(tempo)} y={axisY - (index ? 30 : 14)} fontSize="11.5" textAnchor="middle" fill={INK}>{`${team} ${one(tempo)}`}</text>
            </g>)}
            <g><title>{`This game ${value.pace}`}</title>
                <path d={`M${x(value.pace)} ${axisY - 8}l8 8l-8 8l-8 -8z`} fill={INK} />
                <text x={x(value.pace)} y={axisY + 40} fontSize="12" fontWeight="600" textAnchor="middle" fill={INK}>{`This game ${one(value.pace)}`}</text>
            </g>
        </svg>
    </Figure>;
}

/** Game Score against the player's season average: who shined, who slipped. */
export function GameScoreChart({ store }) {
    const { away, home } = store.teams;
    const rows = [away, home].flatMap((team) => (store.tables?.players?.[team] || [])
        .filter((row) => (row.minutes || 0) >= 8 && row.game_score != null)
        .map((row) => ({ ...row, team })));
    if (!rows.length) return null;
    const gap = (row) => row.game_score - (row.season_game_score ?? row.game_score);
    rows.sort((a, b) => gap(b) - gap(a) || b.game_score - a.game_score);
    const values = rows.flatMap((row) => [row.game_score, row.season_game_score]).filter((v) => v != null);
    const ticks = niceTicks(Math.min(0, ...values), Math.max(...values));
    const lo = ticks[0], hi = ticks.at(-1);
    const W = 640, left = 150, right = 70, rowH = 24, top = 22;
    const x = (v) => left + ((v - lo) / (hi - lo)) * (W - left - right - 24);
    const H = top + rows.length * rowH + 8;
    const hasSeason = rows.some((row) => row.season_game_score != null);
    return <Figure title="Game Score this game against each player's season average (8+ minutes)"
        note={hasSeason ? "Filled dot: this game. Hollow dot: his average over earlier games this season. Sorted by the gap." : "No earlier games this season yet, so only this game is shown."}>
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Game Score against season average by player" className="w-full">
            {ticks.map((tick) => <g key={tick}>
                <line x1={x(tick)} x2={x(tick)} y1={top - 6} y2={H - 4} stroke={GRID} strokeWidth={tick === 0 ? 1.25 : 1} />
                <text x={x(tick)} y={top - 10} fontSize="11" textAnchor="middle" fill={MUTED}>{tick}</text>
            </g>)}
            {hasSeason && <text x={W - right + 10} y={top - 10} fontSize="11" fill={MUTED}>vs avg</text>}
            {rows.map((row, index) => {
                const y = top + index * rowH + rowH / 2;
                const color = row.team === away ? AWAY : HOME;
                const season = row.season_game_score;
                return <g key={`${row.team}-${row.player}`}>
                    <title>{`${row.player} (${row.team}): Game Score ${one(row.game_score)}${season != null ? `, season ${one(season)}` : ""}`}</title>
                    <text x="0" y={y + 4} fontSize="12" fill={INK}>{row.player}</text>
                    {season != null && <line x1={x(season)} x2={x(row.game_score)} y1={y} y2={y} stroke={color} strokeWidth="2" strokeOpacity="0.6" />}
                    {season != null && <circle cx={x(season)} cy={y} r="4.5" fill="var(--color-surface)" stroke={color} strokeWidth="2" />}
                    <circle cx={x(row.game_score)} cy={y} r="5" fill={color} />
                    <text x={W - right + 10} y={y + 4} fontSize="11.5" fill={MUTED}>{season != null ? signedOne(row.game_score - season) : one(row.game_score)}</text>
                </g>;
            })}
        </svg>
    </Figure>;
}

/** On-court plus-minus per player, bars about zero. */
export function OnOffBars({ store, team, color }) {
    const rows = (store.tables?.lineups?.[team]?.onoff || []).filter((row) => row.on?.minutes >= 3)
        .sort((a, b) => b.on.plus_minus - a.on.plus_minus);
    if (!rows.length) return null;
    const W = 640, left = 150, right = 120, rowH = 22;
    const peak = Math.max(4, ...rows.map((row) => Math.abs(row.on.plus_minus)));
    const zero = left + (W - left - right) / 2;
    const scale = (W - left - right) / 2 / peak;
    return <Figure title={`${team}: plus-minus with each player on the floor`}>
        <svg viewBox={`0 0 ${W} ${rows.length * rowH + 4}`} role="img" aria-label={`${team} on-court plus-minus by player`} className="w-full">
            <line x1={zero} x2={zero} y1="0" y2={rows.length * rowH + 4} stroke={GRID} strokeWidth="1.25" />
            {rows.map((row, index) => {
                const y = index * rowH + 4, pm = row.on.plus_minus;
                const width = Math.max(2, Math.abs(pm) * scale);
                return <g key={row.player}>
                    <title>{`${row.player}: ${signed(pm)} in ${one(row.on.minutes)} minutes on, ${signed(row.off?.plus_minus)} in ${one(row.off?.minutes)} off`}</title>
                    <text x="0" y={y + 12} fontSize="12" fill={INK}>{row.player}</text>
                    <rect x={pm >= 0 ? zero : zero - width} y={y + 2} width={width} height="13" rx="4" fill={color} fillOpacity={pm >= 0 ? 1 : 0.45} />
                    <text x={W - right + 10} y={y + 12} fontSize="11.5" fill={MUTED}>{`${signed(pm)} · ${one(row.on.minutes)} min`}</text>
                </g>;
            })}
        </svg>
    </Figure>;
}

/**
 * Impact against scoring: plus-minus per 40 on the floor (y) against points
 * per 40 (x). High and to the left = impact the box score misses.
 */
export function ImpactScatter({ metrics, away, home, tags }) {
    const points = metrics.map((metric) => ({ ...metric.value, player: metric.player, team: metric.team }))
        .filter((p) => p.pm_per_40 != null && p.points_per_40 != null);
    if (points.length < 3) return null;
    const W = 640, H = 320, padL = 44, padR = 16, padT = 30, padB = 40;
    const xs = points.map((p) => p.points_per_40), ys = points.map((p) => p.pm_per_40);
    const xTicks = niceTicks(0, Math.max(10, ...xs)), xHi = xTicks.at(-1);
    const yTicks = niceTicks(-Math.max(10, ...ys.map(Math.abs)) * 1.1, Math.max(10, ...ys.map(Math.abs)) * 1.1);
    const yPeak = Math.max(Math.abs(yTicks[0]), yTicks.at(-1));
    const x = (v) => padL + (v / xHi) * (W - padL - padR);
    const y = (v) => padT + (1 - (v + yPeak) / (2 * yPeak)) * (H - padT - padB);
    // Label only the standouts so names never pile up: highest and lowest impact per team.
    // A label goes left of its dot when another dot sits where the label would.
    const crowded = (p) => points.some((q) => q !== p && x(q.points_per_40) - x(p.points_per_40) > 0
        && x(q.points_per_40) - x(p.points_per_40) < 80 && Math.abs(y(q.pm_per_40) - y(p.pm_per_40)) < 12);
    const labeled = new Set([away, home].flatMap((team) => {
        const own = points.filter((p) => p.team === team).sort((a, b) => b.pm_per_40 - a.pm_per_40);
        return [own[0], own.at(-1)].filter(Boolean).map((p) => p.player);
    }));
    return <Figure title="Impact against scoring, per 40 minutes on the floor"
        note="Up = the team outscored opponents with him on the floor. Left = he scored little. Players high and to the left made an impact the box score misses.">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="On-court plus-minus per 40 against points per 40, by player" className="w-full">
            {yTicks.filter((tick) => Math.abs(tick) <= yPeak).map((tick) => <g key={tick}>
                <line x1={padL} x2={W - padR} y1={y(tick)} y2={y(tick)} stroke={GRID} strokeWidth={tick === 0 ? 1.25 : 1} />
                <text x={padL - 6} y={y(tick) + 4} fontSize="11" textAnchor="end" fill={MUTED}>{signed(tick)}</text>
            </g>)}
            {xTicks.map((tick) => <text key={tick} x={x(tick)} y={H - padB + 16} fontSize="11" textAnchor="middle" fill={MUTED}>{tick}</text>)}
            <text x={(padL + W - padR) / 2} y={H - 6} fontSize="11.5" textAnchor="middle" fill={MUTED}>Points per 40 minutes</text>
            <text x={padL} y="12" fontSize="11.5" fill={MUTED}>Plus-minus per 40 minutes</text>
            {points.map((p) => <g key={`${p.team}-${p.player}`}>
                <title>{`${p.player} (${p.team}): ${signedOne(p.pm_per_40)} per 40, ${one(p.points_per_40)} points per 40${tags[p.player] ? ` · ${tags[p.player]}` : ""}`}</title>
                <circle cx={x(p.points_per_40)} cy={y(p.pm_per_40)} r="6" fill={p.team === away ? AWAY : HOME} stroke="var(--color-surface)" strokeWidth="2" />
                {labeled.has(p.player) && <text x={x(p.points_per_40) + (crowded(p) ? -9 : 9)} y={y(p.pm_per_40) + 4} fontSize="11.5" fill={INK}
                    textAnchor={crowded(p) ? "end" : "start"} stroke="var(--color-surface)" strokeWidth="3" paintOrder="stroke">{lastName(p.player)}</text>}
            </g>)}
        </svg>
    </Figure>;
}

// ------------------------------------------------------------------ tables

function PlayerTable({ store, team }) {
    const rows = store.tables?.players?.[team] || [];
    if (!rows.length) return null;
    return <Table caption={`${team} players, game against season`} head={[["Player", false], ["MIN", true], ["PTS", true], ["Avg", true], ["REB", true], ["AST", true], ["TO", true], ["TS%", true], ["USG", true]]}
        rows={rows.map((row) => [row.player + (row.starter ? "*" : ""), whole(row.minutes), whole(row.points), one(row.season_points),
            whole(row.rebounds), whole(row.assists), whole(row.turnovers), one(row.ts), one(row.usage)])} />;
}

const LINEUP_GROUPS = [["units", "Units"], ["pairs", "Pairs"], ["trios", "Trios"]];

function LineupTables({ store, team }) {
    const [kind, setKind] = useState("units");
    const tables = store.tables?.lineups?.[team];
    if (!tables) return <p className="text-[12.5px] text-slate-500">Lineups for {team} did not pass the integrity check, so none are shown.</p>;
    const rows = (tables[kind] || []).filter((row) => row.minutes > 0).slice(0, 8);
    return <div className="space-y-2">
        <div className="flex items-center justify-between gap-3">
            <p className="text-[12.5px] font-medium text-slate-300">{team} lineups</p>
            <div className="segmented segmented-sm" role="group" aria-label={`${team} lineup groups`}>
                {LINEUP_GROUPS.map(([key, label]) => <button key={key} type="button" aria-pressed={kind === key} data-active={kind === key} onClick={() => setKind(key)} className="segmented-item">{label}</button>)}
            </div>
        </div>
        <Table caption={`${team} ${kind}`} wrapFirst head={[["Players", false], ["MIN", true], ["+/-", true], ["Net/100", true]]}
            rows={rows.map((row) => [<span key="p" title={row.players.join(", ")}>{row.players.map(lastName).join(", ")}</span>, one(row.minutes), signed(row.plus_minus), signedOne(row.net_per_100)])} />
    </div>;
}

/** Per-player roles merged from five metric families into one table. */
function RoleTable({ byGroup, team }) {
    const players = {};
    const put = (group, fn) => (byGroup[group] || []).filter((m) => m.team === team && m.player).forEach((m) => {
        players[m.player] = { ...(players[m.player] || {}), ...fn(m.value || {}) };
    });
    put("play.assist_points", (v) => ({ astPts: v.points }));
    put("play.load", (v) => ({ load: v.share }));
    put("style.self_created", (v) => ({ self: v.share }));
    put("hustle.rebound_share", (v) => ({ reb: v.share }));
    put("hustle.per40", (v) => ({ stocks: v.stocks_per_40, fouls: v.fouls_per_40 }));
    const rows = Object.entries(players).sort((a, b) => (b[1].load ?? -1) - (a[1].load ?? -1));
    return <Table caption={`${team} roles`} head={[["Player", false], ["Load%", true], ["Self-cr%", true], ["AST pts", true], ["REB%", true], ["Stocks/40", true], ["Fouls/40", true]]}
        rows={rows.map(([name, r]) => [name, one(r.load), one(r.self), whole(r.astPts), one(r.reb), one(r.stocks), one(r.fouls)])} />;
}

/** Every run with who started and ended it and how the other team answered. */
function RunsTable({ byGroup }) {
    const order = (m) => Number(String(m.id).match(/(\d+)$/)?.[1] ?? 0);
    const runs = [...(byGroup["runs.runs"] || [])].filter((m) => m.value?.points).sort((p, q) => order(p) - order(q));
    if (!runs.length) return null;
    const roles = [...(byGroup["timing.run_roles"] || [])].sort((p, q) => order(p) - order(q));
    const answers = [...(byGroup["runs.response"] || [])].sort((p, q) => order(p) - order(q));
    return <Table caption="Runs of 8-0 or more" wrapFirst head={[["Run", false], ["When", false], ["Started", false], ["Ended", false], ["Next 5 possessions", true]]}
        rows={runs.map((run, index) => {
            const role = roles[index]?.value || {}, answer = answers[index]?.value;  // Answering team first.
            return [`${run.value.team} ${run.value.points}-0`, `${run.value.start} to ${run.value.end}`, role.starter ? lastName(role.starter) : "—",
                role.stopper ? lastName(role.stopper) : "—", answer ? `${answers[index].team} ${answer.points}-${answer.opponent_points}` : "—"];
        })} />;
}

function TimeoutTable({ byGroup }) {
    const rows = (byGroup["runs.timeouts"] || []).filter((m) => m.value?.before && m.value?.after);
    if (!rows.length) return null;
    const when = (m) => String(m.text).split(":").slice(0, 2).join(":").replace(/ timeout at /, " · ");
    return <Table caption="Scoring around each timeout" head={[["Timeout", false], ["6 before (for-against)", true], ["6 after", true]]}
        rows={rows.map((m) => [when(m), `${m.value.before.points}-${m.value.before.allowed}`, `${m.value.after.points}-${m.value.after.allowed}`])} />;
}

/** Shot creation side by side, from seven metric families. */
function ShotTable({ byGroup, away, home }) {
    const of = (group, team) => (byGroup[group] || []).find((m) => m.team === team)?.value;
    const luck = (team, kind) => (byGroup["shots.luck"] || []).find((m) => m.team === team && String(m.text).includes(` ${kind} `))?.value;
    const types = (v) => v ? ["dunk", "layup", "tip", "jumper"].filter((k) => v[k]).map((k) => `${k}s ${v[k].made}-${v[k].attempts}`).join(" · ") : "—";
    const vsSeason = (v) => v ? `${one(v.game)}% vs ${one(v.season)}%` : "—";
    const row = (label, fn) => [label, fn(away), fn(home)];
    const rows = [
        row("Assisted field goals", (t) => { const v = of("shots.assisted", t); return v ? `${v.assisted} of ${v.made} (${one(v.pct)}%)` : "—"; }),
        row("Shot types", (t) => types(of("shots.types", t))),
        row("Second-chance points", (t) => { const v = of("shots.putbacks", t); return v ? `${v.second_chance_points} (putbacks ${v.putback_points} on ${v.putback_attempts})` : "—"; }),
        row("Transition points", (t) => { const v = of("shots.transition", t); return v ? `${v.points} on ${v.chances} shots` : "—"; }),
        row("Three-point rate", (t) => vsSeason(of("shots.three_rate", t))),
        row("Paint points", (t) => whole(of("shots.three_rate", t)?.paint_points)),
        row("3P% vs season", (t) => { const v = luck(t, "3P%"); return v ? `${v.made}-${v.attempts}, ${vsSeason(v)}` : "—"; }),
        row("FT% vs season", (t) => { const v = luck(t, "FT%"); return v ? `${v.made}-${v.attempts}, ${vsSeason(v)}` : "—"; }),
        row("Points from free throws", (t) => { const v = of("style.ft_dependence", t); return v ? `${whole(v.ft_points)} (${one(v.share)}%)` : "—"; }),
    ].filter((cells) => cells[1] !== "—" || cells[2] !== "—");
    return <Table caption="Shot creation by team" wrapFirst head={[["", false], [away, true], [home, true]]} rows={rows} />;
}

// ------------------------------------------------------------------ the report

const ZONES = [["rim", "At the rim"], ["short_mid", "Short midrange"], ["long_two", "Long two"], ["corner_three", "Corner three"], ["above_break_three", "Above-the-break three"]];

/**
 * The few sentences each chapter keeps, as [group, how many], most notable
 * first. Only insights no chart or table already shows; everything else is
 * either drawn or left out on purpose.
 */
const CHAPTER_NOTES = {
    game: [["shape.decisive", 1], ["shape.winner_path", 1], ["runs.wp_swings", 1]],
    won: [["eff.deciding", 1]],
    pace: [["pace.labels", 2]],
    stretch: [],
    players: [["players.highs", 1], ["players.role", 1], ["timing.foul_sit", 1]],
    lineups: [["impact.dependency", 2], ["lineups.synergy", 1]],
    roles: [["balance.assist_network", 2]],
    context: [["resume.opponent", 2], ["forecast.compare", 1], ["march.pattern", 1]],
};

/** Role sentences only for players whose role changed. */
const ROLE_CHANGES_ONLY = (metric) => metric.group !== "players.role" || metric.value?.role_change;

/** Renders the analytics store as one continuous report. */
export default function AnalyticsView({ store }) {
    if (!store?.metrics) return <p className="mt-4 text-[13px] leading-5 text-slate-500">The analytics store is not available for this report.</p>;
    const { away, home } = store.teams;
    const byGroup = {};
    for (const metric of store.metrics) (byGroup[metric.group] ||= []).push(metric);
    const first = (group, team) => (byGroup[group] || []).find((m) => !team || m.team === team);
    const notes = (key) => CHAPTER_NOTES[key].flatMap(([group, limit]) => (byGroup[group] || [])
        .filter((m) => !m.below_min_sample && ROLE_CHANGES_ONLY(m))
        .sort((p, q) => (q.salience ?? 0) - (p.salience ?? 0)).slice(0, limit));
    const teams = store.tables?.teams || {};
    const a = teams[away] || {}, h = teams[home] || {};
    const tags = Object.fromEntries((byGroup["impact.rank_vs_usage"] || []).filter((m) => m.value?.tag).map((m) => [m.player, m.value.tag]));

    const leads = first("shape.leads")?.value || {};
    const halves = first("shape.halves")?.value || {};
    const final = store.final || {};
    const factors = { a: first("eff.four_factors", away)?.value, h: first("eff.four_factors", home)?.value };
    const ppp = { a: first("index.possession_value", away)?.value, h: first("index.possession_value", home)?.value };
    const zoneMix = { a: first("shots.zone_mix", away)?.value, h: first("shots.zone_mix", home)?.value };
    const zonePct = (team, zone) => (byGroup["shots.zone_pct"] || []).find((m) => m.team === team && m.value?.zone === zone)?.value;
    const late = first("late.entering")?.value;
    const wp5 = first("late.wp_at_5")?.value;
    const latePlayers = [away, home].flatMap((team) => Object.entries(first("late.players", team)?.value || {})
        .filter(([, line]) => line.points || line.fga || line.fta || line.tov).map(([player, line]) => ({ team, player, ...line })));
    const lateTeam = { a: first("late.team", away)?.value, h: first("late.team", home)?.value };
    const poss = (team) => ({ tov: first("poss.turnovers", team)?.value || {}, reb: first("poss.rebounds", team)?.value || {},
        shares: first("balance.shares", team)?.value || {}, bench: first("balance.bench", team)?.value || {}, gini: first("balance.gini", team)?.value || {} });
    const pa = poss(away), ph = poss(home);
    const zoneText = (mix, made) => `${one(mix?.share)}% · ${made ? `${made.made}-${made.attempts}, ${one(made.pct)}%` : `${mix?.attempts ?? 0} shots`}`;

    return <div className="mt-4 space-y-6" data-analytics-version={store.analytics_version}>
        <div className="flex flex-wrap items-center justify-between gap-2">
            <Legend away={away} home={home} />
            <p className="text-[11.5px] text-slate-500">Computed from the box score and ESPN play-by-play.</p>
        </div>

        <Chapter title="The game">
            <Tiles items={[
                { label: "Final", value: `${final[away]}-${final[home]}`, sub: `${away} · ${home}` },
                halves.halftime && { label: "Halftime", value: `${halves.halftime[away]}-${halves.halftime[home]}` },
                leads.lead_changes != null && { label: "Lead changes · ties", value: `${leads.lead_changes} · ${leads.ties}` },
                leads.pct_ahead && { label: "Time ahead", value: `${whole(leads.pct_ahead[away])}% · ${whole(leads.pct_ahead[home])}%`, sub: `largest leads ${leads.largest?.[away] ?? 0} · ${leads.largest?.[home] ?? 0}` },
            ]} />
            <MarginChart store={store} />
            <RunsTable byGroup={byGroup} />
            <TimeoutTable byGroup={byGroup} />
            <Notes metrics={notes("game")} />
        </Chapter>

        <Chapter title="How it was won">
            {factors.a && factors.h && <Figure title="The four factors" note="TO% is better when lower. The bolder value won the factor.">
                <PairedBars away={away} home={home} label="Four factors by team" rows={[
                    { label: "eFG%", sub: "shooting", a: factors.a.efg, h: factors.h.efg, aText: pct(factors.a.efg), hText: pct(factors.h.efg) },
                    { label: "TO%", sub: "turnovers", better: "lower", a: factors.a.tov, h: factors.h.tov, aText: pct(factors.a.tov), hText: pct(factors.h.tov) },
                    { label: "OREB%", sub: "offensive rebounding", a: factors.a.orb, h: factors.h.orb, aText: pct(factors.a.orb), hText: pct(factors.h.orb) },
                    { label: "FT rate", sub: "free throws per FGA", a: factors.a.ftr, h: factors.h.ftr, aText: one(factors.a.ftr), hText: one(factors.h.ftr) },
                ]} />
            </Figure>}
            {ppp.a && ppp.h && <Figure title="Points per possession">
                <PairedBars shared away={away} home={home} label="Points per possession by window" rows={["first half", "second half", "final 5 minutes"]
                    .filter((key) => ppp.a[key] && ppp.h[key]).map((key) => ({
                        label: key[0].toUpperCase() + key.slice(1), sub: `${ppp.a[key].possessions} · ${ppp.h[key].possessions} possessions`,
                        a: ppp.a[key].ppp, h: ppp.h[key].ppp, aText: two(ppp.a[key].ppp), hText: two(ppp.h[key].ppp) }))} />
            </Figure>}
            <Notes metrics={notes("won")} />
        </Chapter>

        {zoneMix.a && zoneMix.h && <Chapter title="Shots">
            <Figure title="Shot mix: share of each team's field-goal attempts, with makes" note="Bars show how often each team shot from the zone; the label adds makes-attempts and FG%.">
                <PairedBars shared away={away} home={home} label="Shot mix by zone" rows={ZONES.filter(([key]) => zoneMix.a[key] || zoneMix.h[key]).map(([key, label]) => ({
                    label, better: "none", a: zoneMix.a[key]?.share ?? 0, h: zoneMix.h[key]?.share ?? 0,
                    aText: zoneText(zoneMix.a[key], zonePct(away, key)), hText: zoneText(zoneMix.h[key], zonePct(home, key)) }))} />
            </Figure>
            <ShotTable byGroup={byGroup} away={away} home={home} />
        </Chapter>}

        <Chapter title="Pace and style">
            <TempoPlot metric={first("pace.tempo")} away={away} home={home} />
            <Notes metrics={notes("pace")} />
        </Chapter>

        {late && <Chapter title="Down the stretch">
            <Tiles items={[
                late.final_5 && { label: "Entering the final 5", value: `${late.final_5.entering[away]}-${late.final_5.entering[home]}` },
                late.final_5 && { label: "Final 5 scoring", value: `${late.final_5.scored[away]}-${late.final_5.scored[home]}` },
                late.final_2 && { label: "Final 2 scoring", value: `${late.final_2.scored[away]}-${late.final_2.scored[home]}` },
                wp5 && { label: "Win probability at 5:00", value: `${whole(wp5[away])}% · ${whole(wp5[home])}%` },
            ]} />
            <Table caption="Final 5 minutes by team" head={[["Final 5 min", false], ["PTS", true], ["FG", true], ["FT", true], ["TO", true]]}
                rows={[[away, lateTeam.a], [home, lateTeam.h]].filter(([, line]) => line).map(([team, line]) => [team, whole(line.points), split(line.fgm, line.fga), split(line.ftm, line.fta), whole(line.turnovers)])} />
            <Table caption="Final 5 minutes by player" head={[["Player", false], ["PTS", true], ["FG", true], ["FT", true], ["TO", true]]}
                rows={latePlayers.sort((x, y) => y.points - x.points).map((p) => [`${p.player} (${p.team})`, whole(p.points), split(p.fgm, p.fga), split(p.ftm, p.fta), whole(p.tov)])} />
            <Notes metrics={notes("stretch")} />
        </Chapter>}

        <Chapter title="Players">
            <GameScoreChart store={store} />
            {[away, home].map((team) => <div key={team} className="space-y-1.5"><p className="text-[12.5px] font-medium text-slate-300">{team}</p><PlayerTable store={store} team={team} /></div>)}
            <p className="text-[11.5px] text-slate-500">* started · Avg = points per game over earlier games this season</p>
            <Notes metrics={notes("players")} />
        </Chapter>

        <Chapter title="Lineups and impact">
            <ImpactScatter metrics={byGroup["impact.hidden_value"] || []} away={away} home={home} tags={tags} />
            <OnOffBars store={store} team={away} color={AWAY} />
            <OnOffBars store={store} team={home} color={HOME} />
            {[away, home].map((team) => <LineupTables key={team} store={store} team={team} />)}
            <Notes metrics={notes("lineups")} />
        </Chapter>

        <Chapter title="Roles and possessions">
            {[away, home].map((team) => <div key={team} className="space-y-1.5"><p className="text-[12.5px] font-medium text-slate-300">{team} roles</p><RoleTable byGroup={byGroup} team={team} /></div>)}
            <p className="text-[11.5px] leading-4 text-slate-500">Load% = his points plus assist points as a share of team points while he played. Self-cr% = share of his field-goal points that were unassisted. REB% = share of available rebounds while he played.</p>
            <Table caption="Possession battles and balance" head={[["", false], [away, true], [home, true]]} rows={[
                ["Turnovers (live · dead)", `${whole(pa.tov.turnovers)} (${whole(pa.tov.live)} · ${whole(pa.tov.dead)})`, `${whole(ph.tov.turnovers)} (${whole(ph.tov.live)} · ${whole(ph.tov.dead)})`],
                ["Opponent points off them", whole(pa.tov.points_off), whole(ph.tov.points_off)],
                ["Offensive rebounds", whole(pa.reb.offensive_rebounds), whole(ph.reb.offensive_rebounds)],
                ["Second-chance points", whole(pa.reb.second_chance_points), whole(ph.reb.second_chance_points)],
                ["Defensive rebound rate", pct(pa.reb.defensive_rebound_pct), pct(ph.reb.defensive_rebound_pct)],
                ["FG", split(a.fgm, a.fga), split(h.fgm, h.fga)], ["3PT", split(a.fg3m, a.fg3a), split(h.fg3m, h.fg3a)], ["FT", split(a.ftm, a.fta), split(h.ftm, h.fta)],
                ["Assists · steals · blocks", `${whole(a.ast)} · ${whole(a.stl)} · ${whole(a.blk)}`, `${whole(h.ast)} · ${whole(h.stl)} · ${whole(h.blk)}`],
                ["Top scorer · top 3 share", `${pct(pa.shares.top_share)} · ${pct(pa.shares.top3_share)}`, `${pct(ph.shares.top_share)} · ${pct(ph.shares.top3_share)}`],
                ["Double-figure scorers", whole(pa.shares.double_figures), whole(ph.shares.double_figures)],
                ["Bench points (minutes)", `${whole(pa.bench.points)} (${whole(pa.bench.minutes)})`, `${whole(ph.bench.points)} (${whole(ph.bench.minutes)})`],
                ["Scoring Gini (0 even, 1 one scorer)", two(pa.gini.gini), two(ph.gini.gini)],
            ]} />
            <Notes metrics={notes("roles")} />
        </Chapter>

        <Chapter title="Context">
            <Notes metrics={notes("context")} />
        </Chapter>
    </div>;
}
