import { useMemo, useState } from "react";
import { SIDE_COLOR, boxScore, snapshotAt, stamp } from "../../lib/pivotStats";
import { HALF, periodEnd } from "../../lib/pivotSync";

/**
 * The Analytics tab: booklet-style numbers at your point in the game. Charts come from the plays you've reached;
 * tables come from the latest server snapshot at or before them (taken at timeouts, period ends and every four
 * minutes), so nothing past your sync point appears.
 */
const pct = (value, digits = 0) => (value == null ? "–" : `${(value * 100).toFixed(digits)}%`);
const num = (value, digits = 2) => (value == null ? "–" : Number(value).toFixed(digits));
const signed = (value) => (value == null ? "–" : `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(Math.round(value))}`);
const abbr = (feed, side) => feed.teams?.[side]?.abbreviation || feed.teams?.[side]?.name || side;
// The last two split the threes ESPN located (indented under Three; hidden when it located none).
const ZONES = [["rim", "At the rim"], ["short_mid", "Short mid"], ["long_two", "Long two"], ["three", "Three"],
    ["corner_three", "Corner three", true], ["above_break_three", "Above the break", true]];

function Card({ title, note, children }) {
    return <section className="rounded-xl bg-white/[0.03] p-3">
        <div className="mb-2 flex items-baseline justify-between gap-2">
            <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{title}</h3>
            {note && <span className="truncate text-[10.5px] text-slate-500">{note}</span>}
        </div>
        {children}
    </section>;
}

function Legend({ feed }) {
    return <div className="mb-1.5 flex gap-3 text-[11px] text-slate-300">
        {["away", "home"].map((side) => <span key={side} className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className="h-2 w-2 rounded-sm" style={{ background: SIDE_COLOR[side] }} />{abbr(feed, side)}
        </span>)}
    </div>;
}

function Tip({ tip }) {
    if (!tip) return null;
    return <div role="status" className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-md bg-raised px-2 py-1 text-[11px] text-slate-100 shadow-lg ring-1 ring-line-strong"
        style={{ left: tip.x, top: tip.y - 6 }}>{tip.text}</div>;
}

// --- Score margin over the game ------------------------------------------------------------------------------

function MarginChart({ feed, upto }) {
    const [tip, setTip] = useState(null);
    const points = useMemo(() => {
        const rows = [{ t: 0, m: 0, a: 0, h: 0, label: "Tipoff" }];
        for (let i = 0; i <= upto && i < feed.events.length; i += 1) {
            const e = feed.events[i];
            if (e.a - e.h !== rows.at(-1).m || e.a + e.h !== rows.at(-1).a + rows.at(-1).h) rows.push({ t: e.t, m: e.a - e.h, a: e.a, h: e.h, label: stamp(e) });
        }
        return rows;
    }, [feed.events, upto]);
    const last = feed.events[upto];
    const total = Math.max(2 * HALF, last ? periodEnd(Math.max(2, last.period)) : 2 * HALF);
    const top = Math.max(6, ...points.map((p) => Math.abs(p.m)));
    const W = 340, H = 120, PAD = 4;
    const x = (t) => (t / total) * W;
    const y = (m) => H / 2 - (m / top) * (H / 2 - PAD);
    const now = last ? last.t : 0;
    const steps = points.flatMap((p, i) => (i ? [[p.t, points[i - 1].m], [p.t, p.m]] : [[p.t, p.m]])).concat([[now, points.at(-1).m]]);
    const line = steps.map(([t, m], i) => `${i ? "L" : "M"}${x(t).toFixed(1)},${y(m).toFixed(1)}`).join(" ");
    const area = `${line} L${x(now).toFixed(1)},${y(0)} L0,${y(0)} Z`;
    const move = (event) => {
        const box = event.currentTarget.getBoundingClientRect();
        const t = ((event.clientX - box.left) / box.width) * total;
        const point = points.reduce((best, p) => (p.t <= t ? p : best), points[0]);
        const lead = point.m === 0 ? "Tied" : `${abbr(feed, point.m > 0 ? "away" : "home")} by ${Math.abs(point.m)}`;
        setTip({ x: (x(point.t) / W) * box.width, y: (y(point.m) / H) * box.height, text: `${point.label} · ${abbr(feed, "away")} ${point.a}–${point.h} ${abbr(feed, "home")} · ${lead}` });
    };
    const leadAway = Math.max(0, ...points.map((p) => p.m)), leadHome = Math.max(0, ...points.map((p) => -p.m));
    return <Card title="Score margin" note={`Largest leads: ${abbr(feed, "away")} ${leadAway}, ${abbr(feed, "home")} ${leadHome}`}>
        <div className="relative">
            <svg viewBox={`0 0 ${W} ${H}`} className="block h-[120px] w-full" preserveAspectRatio="none" onMouseMove={move} onMouseLeave={() => setTip(null)}
                role="img" aria-label={`Score margin through ${last ? stamp(last) : "tipoff"}`}>
                <defs>
                    <clipPath id="pv-above"><rect x="0" y="0" width={W} height={y(0)} /></clipPath>
                    <clipPath id="pv-below"><rect x="0" y={y(0)} width={W} height={H - y(0)} /></clipPath>
                </defs>
                <line x1={x(HALF)} x2={x(HALF)} y1="0" y2={H} stroke="var(--color-line)" strokeDasharray="2 3" vectorEffect="non-scaling-stroke" />
                <path d={area} fill={SIDE_COLOR.away} fillOpacity="0.22" clipPath="url(#pv-above)" />
                <path d={area} fill={SIDE_COLOR.home} fillOpacity="0.22" clipPath="url(#pv-below)" />
                <line x1="0" x2={W} y1={y(0)} y2={y(0)} stroke="var(--color-line-strong)" vectorEffect="non-scaling-stroke" />
                <path d={line} fill="none" stroke="var(--color-slate-200)" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
            </svg>
            <Tip tip={tip} />
            <span className="pointer-events-none absolute left-1 top-0.5 text-[10.5px] text-slate-400">{abbr(feed, "away")} ahead</span>
            <span className="pointer-events-none absolute bottom-0.5 left-1 text-[10.5px] text-slate-400">{abbr(feed, "home")} ahead</span>
        </div>
    </Card>;
}

// --- Points per four-minute segment --------------------------------------------------------------------------

function segmentsOf(events, upto) {
    const rows = [];
    const index = (t) => (t <= 2 * HALF ? Math.min(9, Math.floor(Math.max(0, t - 0.001) / 240)) : 10 + Math.floor((t - 2 * HALF - 0.001) / 300));
    let a = 0, h = 0;
    for (let i = 0; i <= upto && i < events.length; i += 1) {
        const e = events[i];
        const k = index(e.t);
        while (rows.length <= k) rows.push({ away: 0, home: 0 });
        if (e.a > a) rows[k].away += e.a - a;
        if (e.h > h) rows[k].home += e.h - h;
        a = e.a; h = e.h;
    }
    return rows.map((row, k) => ({ ...row, label: k < 10 ? `${k < 5 ? "H1" : "H2"} ${20 - (k % 5) * 4}:00–${16 - (k % 5) * 4}:00` : `OT${k - 9}` }));
}

function SegmentChart({ feed, upto }) {
    const [tip, setTip] = useState(null);
    const rows = useMemo(() => segmentsOf(feed.events, upto), [feed.events, upto]);
    if (!rows.length) return null;
    const top = Math.max(8, ...rows.flatMap((r) => [r.away, r.home]));
    const slots = Math.max(10, rows.length), W = 340, H = 96, slot = W / slots, bar = Math.max(4, (slot - 6) / 2);
    const y = (v) => (v / top) * (H - 14);
    return <Card title="Points by four-minute stretch" note="Dashed line: halftime">
        <Legend feed={feed} />
        <div className="relative">
            <svg viewBox={`0 0 ${W} ${H}`} className="block h-24 w-full" onMouseLeave={() => setTip(null)} role="img" aria-label="Points scored by each team in each four-minute stretch">
                <line x1={slot * 5} x2={slot * 5} y1="0" y2={H} stroke="var(--color-line)" strokeDasharray="2 3" />
                <line x1="0" x2={W} y1={H - 0.5} y2={H - 0.5} stroke="var(--color-line-strong)" />
                {rows.map((row, k) => ["away", "home"].map((side, j) => {
                    const height = y(row[side]), left = k * slot + 2 + j * (bar + 2);
                    return <g key={`${k}-${side}`}>
                        {height > 0 && <path d={`M${left},${H} V${H - height + Math.min(2, height)} Q${left},${H - height} ${left + Math.min(2, bar / 2)},${H - height} H${left + bar - Math.min(2, bar / 2)} Q${left + bar},${H - height} ${left + bar},${H - height + Math.min(2, height)} V${H} Z`} fill={SIDE_COLOR[side]} />}
                        <rect x={left - 1} y="0" width={bar + 2} height={H} fill="transparent"
                            onMouseEnter={(event) => {
                                const box = event.currentTarget.ownerSVGElement.getBoundingClientRect();
                                setTip({ x: ((left + bar / 2) / W) * box.width, y: ((H - height) / H) * box.height, text: `${row.label} · ${abbr(feed, side)} ${row[side]}` });
                            }} />
                    </g>;
                }))}
            </svg>
            <Tip tip={tip} />
        </div>
    </Card>;
}

// --- Shot zones -----------------------------------------------------------------------------------------------

function ZoneChart({ feed, snap }) {
    if (!snap) return null;
    const teams = snap.teams;
    return <Card title="Shot profile" note="Bar: share of shots">
        <Legend feed={feed} />
        <div className="space-y-2">{ZONES.filter(([zone, , sub]) => !sub || ["away", "home"].some((side) => teams[side].zones[zone]?.att))
            .map(([zone, label, sub]) => <div key={zone} className={sub ? "pl-3" : ""}>
            <p className="text-[11px] text-slate-400">{label}</p>
            {["away", "home"].map((side) => {
                const z = teams[side].zones[zone] || { made: 0, att: 0, pct: null, share: null };
                return <div key={side} className="mt-0.5 flex items-center gap-2" title={`${abbr(feed, side)} ${label}: ${z.made}-${z.att}, ${pct(z.pct)} (${pct(z.share)} of shots)`}>
                    <div className="h-2.5 flex-1 rounded-sm bg-white/[0.04]">
                        <div className="h-full rounded-sm" style={{ width: `${(z.share || 0) * 100}%`, background: SIDE_COLOR[side] }} />
                    </div>
                    <span className="w-[86px] shrink-0 text-right text-[11.5px] tabular-nums text-slate-300">{z.made}-{z.att} · {pct(z.pct)}</span>
                </div>;
            })}
        </div>)}</div>
    </Card>;
}

// --- Tables ---------------------------------------------------------------------------------------------------

function Table({ head, rows, firstWide = true }) {
    return <div className="-mx-1 overflow-x-auto"><table className="w-full text-[12px] tabular-nums">
        <thead><tr className="text-[10.5px] text-slate-500">{head.map((label, i) => <th key={label + i} className={`px-1 py-1 font-medium ${i === 0 && firstWide ? "text-left" : "text-right"}`}>{label}</th>)}</tr></thead>
        <tbody>{rows.map((row, r) => <tr key={r} className="border-t border-line">{row.map((cell, i) => <td key={i} className={`px-1 py-1.5 ${i === 0 && firstWide ? "text-left text-slate-300" : "text-right text-slate-200"}`}>{cell}</td>)}</tr>)}</tbody>
    </table></div>;
}

function FourFactors({ feed, snap }) {
    const season = feed.season?.teams || {};
    const rows = [["Effective FG%", "efg", pct], ["Turnover rate", "tov", pct], ["Off. rebound rate", "orb", pct], ["Free throws / FGA", "ftr", (v) => num(v)],
        ["Points / possession", "ppp", (v) => num(v)], ["Three-point rate", "three_rate", pct]];
    const cell = (side, key, format) => {
        const now = snap.teams[side].factors[key], usual = season[side]?.offense?.[key];
        return <span>{format(now)}{usual != null && <span className="ml-1 text-[10.5px] text-slate-500">{format(usual)}</span>}</span>;
    };
    return <Card title="Four factors" note="Tonight, then season average in gray">
        <Table head={["", abbr(feed, "away"), abbr(feed, "home")]} rows={rows.map(([label, key, format]) => [label, cell("away", key, format), cell("home", key, format)])} />
    </Card>;
}

function Possessions({ feed, snap }) {
    const t = snap.teams;
    const line = (side, key) => t[side].line[key];
    const assisted = (side) => (line(side, "fgm") ? pct(line(side, "assisted") / line(side, "fgm")) : "–");
    const pace = snap.t >= 300 ? ((line("away", "poss") + line("home", "poss")) / 2 / snap.t) * 2 * HALF : null;
    const tempo = (side) => feed.season?.teams?.[side]?.kenpom?.tempo;
    return <Card title="Possession battles" note={pace ? `Pace ${pace.toFixed(0)} per 40${tempo("away") && tempo("home") ? ` · KenPom ${tempo("away").toFixed(0)} / ${tempo("home").toFixed(0)}` : ""}` : null}>
        <Table head={["", abbr(feed, "away"), abbr(feed, "home")]} rows={[
            ["Possessions", line("away", "poss"), line("home", "poss")],
            ["Transition points", line("away", "transition"), line("home", "transition")],
            ["Second-chance points", line("away", "second_chance"), line("home", "second_chance")],
            ["Points off turnovers", line("away", "off_turnover"), line("home", "off_turnover")],
            ["Assisted baskets", assisted("away"), assisted("home")],
            ["Longest FG drought", `${Math.floor(t.away.droughts.longest / 60)}:${String(t.away.droughts.longest % 60).padStart(2, "0")}`, `${Math.floor(t.home.droughts.longest / 60)}:${String(t.home.droughts.longest % 60).padStart(2, "0")}`],
        ]} />
    </Card>;
}

function Lineups({ feed, snap }) {
    const sides = ["away", "home"].filter((side) => snap.teams[side].lineups);
    if (!sides.length) return <Card title="Lineups"><p className="text-[12px] text-slate-500">Lineups aren’t available: ESPN’s substitutions don’t add up to five players on the floor.</p></Card>;
    return <>
        <Card title="Five-man units" note="90+ seconds together">
            {sides.map((side) => <div key={side} className="mb-2 last:mb-0">
                <p className="mb-1 text-[11px] font-semibold" style={{ color: SIDE_COLOR[side] }}>{abbr(feed, side)}</p>
                {!snap.teams[side].lineups.units.length ? <p className="text-[12px] text-slate-500">No unit has played 90 seconds yet.</p>
                    : <Table head={["Unit", "Min", "+/−"]} rows={snap.teams[side].lineups.units.map((u) => [<span key="n" className="block text-[11.5px] leading-4">{u.names.join(", ")}</span>, u.minutes.toFixed(1), signed(u.plus_minus)])} />}
            </div>)}
        </Card>
        <Card title="On and off the floor" note="Net per 100 possessions · Off needs 4+ min">
            {sides.map((side) => <div key={side} className="mb-2 last:mb-0">
                <p className="mb-1 text-[11px] font-semibold" style={{ color: SIDE_COLOR[side] }}>{abbr(feed, side)}</p>
                <Table head={["Player", "Min", "+/−", "On", "Off"]} rows={snap.teams[side].lineups.onoff.map((r) => [
                    <span key="n" className="block max-w-[120px] truncate">{feed.roster?.[r.id]?.short || r.name}</span>, r.minutes.toFixed(1), signed(r.plus_minus), signed(r.on_net), r.off_minutes >= 4 ? signed(r.off_net) : "–"])} />
            </div>)}
        </Card>
    </>;
}

function PlayersVsSeason({ feed, upto }) {
    const box = useMemo(() => boxScore(feed.events, upto, feed.roster), [feed.events, feed.roster, upto]);
    const season = feed.season?.players || {};
    const sides = ["away", "home"].filter((side) => box[side].some((row) => season[row.id]));
    if (!sides.length) return null;
    return <Card title="Players against their season" note="Tonight · season per game">
        {sides.map((side) => <div key={side} className="mb-2 last:mb-0">
            <p className="mb-1 text-[11px] font-semibold" style={{ color: SIDE_COLOR[side] }}>{abbr(feed, side)}</p>
            <Table head={["Player", "PTS", "avg", "REB", "avg", "AST", "avg"]} rows={box[side].filter((row) => season[row.id]).slice(0, 7).map((row) => {
                const s = season[row.id];
                const high = row.pts > s.high ? " ★" : "";
                return [<span key="n" className="block max-w-[110px] truncate">{row.short || row.name}{high}</span>, row.pts, <span key="p" className="text-slate-500">{s.ppg}</span>,
                    row.reb, <span key="r" className="text-slate-500">{s.rpg}</span>, row.ast, <span key="a" className="text-slate-500">{s.apg}</span>];
            })} />
        </div>)}
        <p className="mt-1 text-[10.5px] text-slate-500">★ already past a season high.</p>
    </Card>;
}

function Keys({ feed }) {
    const keys = feed.keys || {};
    if (!keys.away?.length && !keys.home?.length) return null;
    return <Card title="Keys to the game" note="From each team’s season before tonight">
        {["away", "home"].filter((side) => keys[side]?.length).map((side) => <div key={side} className="mb-2 last:mb-0">
            <p className="mb-1 text-[11px] font-semibold" style={{ color: SIDE_COLOR[side] }}>{feed.teams?.[side]?.name}</p>
            <ul className="space-y-1 text-[12.5px] leading-5 text-slate-300">{keys[side].map((text) => <li key={text} className="flex gap-1.5"><span aria-hidden="true" className="text-slate-500">•</span>{text}</li>)}</ul>
        </div>)}
    </Card>;
}

export default function AnalyticsTab({ feed, upto }) {
    const snap = useMemo(() => snapshotAt(feed, upto), [feed, upto]);
    const asOf = snap ? feed.events.find((event) => event.id === snap.id) : null;
    return <div className="space-y-3">
        <Keys feed={feed} />
        {upto >= 0 && <MarginChart feed={feed} upto={upto} />}
        {upto >= 0 && <SegmentChart feed={feed} upto={upto} />}
        {snap ? <>
            <p className="text-[11px] text-slate-500">Tables as of {asOf ? stamp(asOf) : "the last checkpoint"} (updated at every timeout, period end and four minutes of play).</p>
            <FourFactors feed={feed} snap={snap} />
            <ZoneChart feed={feed} snap={snap} />
            <Possessions feed={feed} snap={snap} />
            <PlayersVsSeason feed={feed} upto={upto} />
            <Lineups feed={feed} snap={snap} />
        </> : <p className="text-[12px] text-slate-500">The first analytics checkpoint comes at the first timeout or four minutes in.</p>}
    </div>;
}
