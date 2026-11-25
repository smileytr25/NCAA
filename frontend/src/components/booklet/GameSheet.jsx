/*
 * One printed page per game for the exported book. A condensed form of the
 * Analytics report: tiles, the margin chart, a side-by-side team comparison
 * with inline bars, shots and the late game, both rotations, and the notes.
 * The chapter's team is always the first column and blue; the opponent orange.
 */

import { watchLine } from "../../lib/watchLine";

const US = "var(--viz-away)";
const THEM = "var(--viz-home)";
const INK = "var(--color-slate-100)";
const MUTED = "var(--color-slate-500)";
const GRID = "var(--color-line)";

const one = (v) => (v == null ? "—" : Number(v).toFixed(1));
const two = (v) => (v == null ? "—" : Number(v).toFixed(2));
const whole = (v) => (v == null ? "—" : String(Math.round(Number(v))));
const signed = (v) => (v == null ? "—" : `${v > 0 ? "+" : ""}${Math.round(v)}`);
const split = (m, a) => (m == null || a == null ? "—" : `${m}-${a}`);

function metric(store, group, team) {
    return (store.metrics || []).find((m) => m.group === group && (!team || m.team === team));
}

function Tile({ label, value, sub }) {
    return <div className="rounded-md px-2 py-1 ring-1 ring-line">
        <p className="text-[8.5px] uppercase tracking-[0.04em] text-slate-500">{label}</p>
        <p className="text-[13px] font-semibold leading-4 tabular-nums text-slate-100">{value}</p>
        {sub && <p className="text-[8.5px] leading-3 text-slate-500">{sub}</p>}
    </div>;
}

function Margin({ store, us, them }) {
    const timeline = store.tables?.timeline;
    if (!timeline?.margin?.length) return null;
    const flip = store.teams.away === us ? 1 : -1;  // The chapter team is always above the line.
    const W = 720, H = 112, padL = 26, padY = 8;
    const total = timeline.game_seconds || 2400;
    const peak = Math.max(6, ...timeline.margin.map((p) => Math.abs(p.margin)));
    const x = (s) => padL + (s / total) * (W - padL - 4);
    const y = (m) => H / 2 - ((m * flip) / peak) * (H / 2 - padY);
    const pts = [[0, 0], ...timeline.margin.map((p) => [p.elapsed, p.margin]), [total, timeline.margin.at(-1).margin]];
    const runs = timeline.events.filter((e) => e.kind === "run");
    return <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Score margin, ${us} above the line`}>
        {runs.map((r, i) => <rect key={i} x={x(r.start)} y={padY} width={Math.max(2, x(r.end) - x(r.start))} height={H - 2 * padY}
            fill={r.team === us ? US : THEM} fillOpacity="0.15" />)}
        <line x1={padL} x2={W - 4} y1={H / 2} y2={H / 2} stroke={GRID} strokeWidth="1.2" />
        {[1200, ...Array.from({ length: Math.max(0, (timeline.periods || 2) - 2) }, (_, i) => 2400 + 300 * i)].map((s) =>
            <line key={s} x1={x(s)} x2={x(s)} y1={padY} y2={H - padY} stroke={MUTED} strokeDasharray="2 3" />)}
        <path d={pts.map(([s, m], i) => `${i ? "L" : "M"}${x(s).toFixed(1)},${y(m).toFixed(1)}`).join(" ")} fill="none" stroke={INK} strokeWidth="1.6" />
        <text x="2" y={padY + 8} fontSize="9" fill={MUTED}>{`+${peak}`}</text>
        <text x="2" y={H - padY} fontSize="9" fill={MUTED}>{`-${peak}`}</text>
        <text x={padL + 4} y={padY + 9} fontSize="9" fill={MUTED}>{us} ahead</text>
        <text x={padL + 4} y={H - padY - 2} fontSize="9" fill={MUTED}>{them} ahead</text>
    </svg>;
}

/** Comparison rows with two inline bars; ``better`` marks which way wins (null: neither). */
function Compare({ rows, us, them }) {
    return <table className="w-full text-[10.5px] leading-[15px]">
        <thead><tr className="text-slate-500"><th className="pb-0.5 text-left font-medium" /><th className="w-[30%] pb-0.5 text-right font-medium" style={{ color: US }}>{us}</th><th className="w-[30%] pb-0.5 text-right font-medium" style={{ color: THEM }}>{them}</th></tr></thead>
        <tbody>{rows.filter((r) => r.a != null || r.b != null).map((r) => {
            const top = Math.max(Math.abs(Number(r.a) || 0), Math.abs(Number(r.b) || 0), 0.0001);
            const win = r.better === "lower" ? (r.a < r.b ? "a" : r.b < r.a ? "b" : null) : r.better === null ? null : (r.a > r.b ? "a" : r.b > r.a ? "b" : null);
            const cell = (v, text, color, side) => <td className="py-[1px]"><div className="flex items-center justify-end gap-1">
                <span className={`tabular-nums ${win === side ? "font-semibold text-slate-100" : "text-slate-300"}`}>{text ?? v}</span>
                <span className="inline-block h-[6px] rounded-sm" style={{ width: `${Math.max(2, (Math.abs(Number(v) || 0) / top) * 34)}px`, background: color }} />
            </div></td>;
            return <tr key={r.label} className="border-t border-line"><td className="whitespace-nowrap py-[1px] pr-1 text-slate-300">{r.label}</td>{cell(r.a, r.aText, US, "a")}{cell(r.b, r.bText, THEM, "b")}</tr>;
        })}</tbody>
    </table>;
}

function Rotation({ store, team, color }) {
    const onoff = Object.fromEntries((store.tables?.lineups?.[team]?.onoff || []).map((r) => [r.player, r.on?.plus_minus]));
    const rows = [...(store.tables?.players?.[team] || [])].sort((a, b) => (b.minutes || 0) - (a.minutes || 0)).slice(0, 8);
    return <table className="w-full text-[10.5px] leading-[15px]">
        <thead><tr className="text-slate-500"><th className="text-left font-semibold" style={{ color }}>{team}</th><th className="text-right font-medium">MIN</th><th className="text-right font-medium">PTS</th><th className="text-right font-medium">GmSc</th><th className="text-right font-medium">vs avg</th><th className="text-right font-medium">+/-</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.player} className="border-t border-line">
            <td className="max-w-[1.6in] truncate pr-1 text-slate-200">{r.player}{r.starter ? "*" : ""}</td>
            <td className="text-right tabular-nums text-slate-300">{whole(r.minutes)}</td>
            <td className="text-right tabular-nums text-slate-300">{whole(r.points)}</td>
            <td className="text-right tabular-nums text-slate-300">{one(r.game_score)}</td>
            <td className="text-right tabular-nums text-slate-400">{r.season_game_score == null ? "—" : `${r.game_score - r.season_game_score > 0 ? "+" : ""}${one(r.game_score - r.season_game_score)}`}</td>
            <td className="text-right tabular-nums text-slate-300">{signed(onoff[r.player])}</td>
        </tr>)}</tbody>
    </table>;
}

const ZONES = [["rim", "Rim"], ["short_mid", "Short mid"], ["long_two", "Long two"], ["corner_three", "Corner 3"], ["above_break_three", "Above-break 3"]];

/** One game on one page, from ``us`` (the chapter's team) perspective. */
export default function GameSheet({ store, report, us, title, result, watch }) {
    const them = store.teams.away === us ? store.teams.home : store.teams.away;
    const t = store.tables?.teams || {}, a = t[us] || {}, b = t[them] || {};
    const final = store.final || {};
    const leads = metric(store, "shape.leads")?.value || {};
    const halves = metric(store, "shape.halves")?.value || {};
    const pace = metric(store, "pace.tempo")?.value;
    const wp5 = metric(store, "late.wp_at_5")?.value;
    const late = metric(store, "late.entering")?.value;
    const ppp = (team, key) => metric(store, "index.possession_value", team)?.value?.[key]?.ppp;
    const val = (group, team, key) => metric(store, group, team)?.value?.[key];
    const zone = (team, key) => (store.metrics || []).find((m) => m.group === "shots.zone_pct" && m.team === team && m.value?.zone === key)?.value;
    const mix = (team, key) => metric(store, "shots.zone_mix", team)?.value?.[key];
    const lateLine = (team) => metric(store, "late.team", team)?.value;
    const runs = (store.tables?.timeline?.events || []).filter((e) => e.kind === "run");
    const notes = report?.scout_notes;
    const march = notes?.teams?.find((row) => row.team === us)?.sections?.find((s) => s.key === "march")?.paragraphs || [];
    const fallback = ["shape.decisive", "impact.dependency", "runs.wp_swings"].map((g) => metric(store, g, g === "impact.dependency" ? us : undefined)?.text).filter(Boolean);

    return <section className="book-sheet booklet-page flex flex-col gap-2">
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1">
            <h3 className="text-[15px] font-semibold text-slate-100">{us} · {title}</h3>
            {result && <span className="text-[14px] font-semibold tabular-nums text-slate-200">{result}</span>}
        </div>
        {watchLine(watch) && <p className="-mt-1 text-[10px] text-slate-400">{watchLine(watch)}</p>}
        <div className="grid grid-cols-6 gap-1.5">
            <Tile label="Final" value={`${final[us]}-${final[them]}`} sub={`${us} · ${them}`} />
            <Tile label="Halftime" value={halves.halftime ? `${halves.halftime[us]}-${halves.halftime[them]}` : "—"} />
            <Tile label="Lead changes · ties" value={leads.lead_changes != null ? `${leads.lead_changes} · ${leads.ties}` : "—"} />
            <Tile label="Time ahead" value={leads.pct_ahead ? `${whole(leads.pct_ahead[us])}% · ${whole(leads.pct_ahead[them])}%` : "—"} sub={leads.largest ? `largest leads ${leads.largest[us] ?? 0} · ${leads.largest[them] ?? 0}` : null} />
            <Tile label="Pace" value={pace ? one(pace.pace) : "—"} sub={pace?.tempo ? `usual ${one(pace.tempo[us])} · ${one(pace.tempo[them])}` : null} />
            <Tile label="Win prob. at 5:00" value={wp5 ? `${whole(wp5[us])}% · ${whole(wp5[them])}%` : "—"} sub={late?.final_5 ? `entering ${late.final_5.entering[us]}-${late.final_5.entering[them]}` : null} />
        </div>
        <Margin store={store} us={us} them={them} />
        <div className="grid grid-cols-2 gap-4">
            <div>
                <p className="mb-0.5 text-[11px] font-semibold text-slate-200">How it was won <span className="font-normal text-slate-500">· ↓ lower wins</span></p>
                <Compare us={us} them={them} rows={[
                    { label: "eFG%", a: a.efg, b: b.efg, aText: one(a.efg), bText: one(b.efg) },
                    { label: "TO% ↓", a: a.tov, b: b.tov, better: "lower", aText: one(a.tov), bText: one(b.tov) },
                    { label: "OREB%", a: a.orb, b: b.orb, aText: one(a.orb), bText: one(b.orb) },
                    { label: "FT rate", a: a.ftr, b: b.ftr, aText: one(a.ftr), bText: one(b.ftr) },
                    { label: "Points per poss.", a: a.possessions ? a.points / a.possessions : null, b: b.possessions ? b.points / b.possessions : null, aText: two(a.possessions ? a.points / a.possessions : null), bText: two(b.possessions ? b.points / b.possessions : null) },
                    { label: "PPP first half", a: ppp(us, "first half"), b: ppp(them, "first half"), aText: two(ppp(us, "first half")), bText: two(ppp(them, "first half")) },
                    { label: "PPP second half", a: ppp(us, "second half"), b: ppp(them, "second half"), aText: two(ppp(us, "second half")), bText: two(ppp(them, "second half")) },
                    { label: "PPP final 5 min", a: ppp(us, "final 5 minutes"), b: ppp(them, "final 5 minutes"), aText: two(ppp(us, "final 5 minutes")), bText: two(ppp(them, "final 5 minutes")) },
                    { label: "Paint points", a: val("shots.three_rate", us, "paint_points"), b: val("shots.three_rate", them, "paint_points") },
                    { label: "Second-chance pts", a: val("shots.putbacks", us, "second_chance_points"), b: val("shots.putbacks", them, "second_chance_points") },
                    { label: "Transition pts", a: val("shots.transition", us, "points"), b: val("shots.transition", them, "points") },
                    { label: "Points off turnovers", a: val("poss.turnovers", them, "points_off"), b: val("poss.turnovers", us, "points_off") },
                    { label: "Turnovers ↓", a: a.tov_count, b: b.tov_count, better: "lower" },
                    { label: "Assists", a: a.ast, b: b.ast },
                ]} />
            </div>
            <div className="flex flex-col gap-2">
                <div>
                    <p className="mb-0.5 text-[11px] font-semibold text-slate-200">Shots: share of attempts · makes</p>
                    <Compare us={us} them={them} rows={ZONES.map(([key, label]) => ({
                        label, better: null, a: mix(us, key)?.share, b: mix(them, key)?.share,
                        aText: mix(us, key) ? `${whole(mix(us, key).share)}% · ${zone(us, key) ? split(zone(us, key).made, zone(us, key).attempts) : "0-0"}` : null,
                        bText: mix(them, key) ? `${whole(mix(them, key).share)}% · ${zone(them, key) ? split(zone(them, key).made, zone(them, key).attempts) : "0-0"}` : null }))
                        .concat([
                            { label: "3PT", a: a.fg3m, b: b.fg3m, aText: split(a.fg3m, a.fg3a), bText: split(b.fg3m, b.fg3a) },
                            { label: "FT", a: a.ftm, b: b.ftm, aText: split(a.ftm, a.fta), bText: split(b.ftm, b.fta) },
                        ])} />
                </div>
                <div>
                    <p className="mb-0.5 text-[11px] font-semibold text-slate-200">Final 5 minutes</p>
                    <Compare us={us} them={them} rows={[
                        { label: "Points", a: lateLine(us)?.points, b: lateLine(them)?.points },
                        { label: "FG", a: lateLine(us)?.fgm, b: lateLine(them)?.fgm, aText: split(lateLine(us)?.fgm, lateLine(us)?.fga), bText: split(lateLine(them)?.fgm, lateLine(them)?.fga) },
                        { label: "FT", a: lateLine(us)?.ftm, b: lateLine(them)?.ftm, aText: split(lateLine(us)?.ftm, lateLine(us)?.fta), bText: split(lateLine(them)?.ftm, lateLine(them)?.fta) },
                        { label: "Turnovers ↓", a: lateLine(us)?.turnovers, b: lateLine(them)?.turnovers, better: "lower" },
                    ]} />
                </div>
                {runs.length > 0 && <p className="text-[10.5px] leading-[15px] text-slate-300"><span className="font-semibold text-slate-200">Runs: </span>
                    {runs.slice(0, 4).map((r) => r.label).join(" · ")}</p>}
            </div>
        </div>
        <div className="grid grid-cols-2 gap-4">
            <Rotation store={store} team={us} color={US} />
            <Rotation store={store} team={them} color={THEM} />
        </div>
        <div className="border-t border-line pt-1 text-[10.5px] leading-[15px] text-slate-300">
            {report?.summary?.text && <p className="mb-0.5">{report.summary.text}</p>}
            {(march.length ? march.map((p) => p.text) : fallback).slice(0, 3).map((text, i) => <p key={i} className="mb-0.5">{march.length ? "▸ " : ""}{text}</p>)}
        </div>
    </section>;
}
