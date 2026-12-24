/*
 * One printed page per game for the exported book, built around what decided
 * the game rather than a fixed list: a headline, the margin ledger (the final
 * margin split exactly into shot-making, turnovers, the glass and the rest),
 * the four storylines worth the most points, how the game compared with the
 * team's own season, then the supporting tables in order of how much they
 * matter for this game, with the rows behind the headline marked.
 * The chapter's team is always the first column and blue; the opponent orange.
 */

import { gameStory, metric } from "../../lib/gameStory";
import { watchLine } from "../../lib/watchLine";
import WinProbabilityChart from "../WinProbabilityChart";

const US = "var(--viz-away)";
const THEM = "var(--viz-home)";
const INK = "var(--color-slate-100)";
const MUTED = "var(--color-slate-500)";
const GRID = "var(--color-line)";
const POS = "var(--color-positive)";
const NEG = "var(--color-negative)";

const one = (v) => (v == null ? "—" : Number(v).toFixed(1));
const two = (v) => (v == null ? "—" : Number(v).toFixed(2));
const whole = (v) => (v == null ? "—" : String(Math.round(Number(v))));
const signed = (v, digits = 0) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`);
const split = (m, a) => (m == null || a == null ? "—" : `${m}-${a}`);

function Margin({ store, us, them, height = 92 }) {
    const timeline = store.tables?.timeline;
    if (!timeline?.margin?.length) return null;
    const flip = store.teams.away === us ? 1 : -1;  // The chapter team is always above the line.
    const W = 720, H = height, padL = 26, padY = 8;
    const total = timeline.game_seconds || 2400;
    const peak = Math.max(6, ...timeline.margin.map((p) => Math.abs(p.margin)));
    const x = (s) => padL + (s / total) * (W - padL - 4);
    const y = (m) => H / 2 - ((m * flip) / peak) * (H / 2 - padY);
    const pts = [[0, 0], ...timeline.margin.map((p) => [p.elapsed, p.margin]), [total, timeline.margin.at(-1).margin]];
    const runs = timeline.events.filter((e) => e.kind === "run");
    return <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Score margin, ${us} above the line`}>
        {runs.map((r, i) => <rect key={i} x={x(r.start)} y={padY} width={Math.max(2, x(r.end) - x(r.start))} height={H - 2 * padY}
            fill={r.team === us ? US : THEM} fillOpacity="0.15" />)}
        <rect x={x(Math.max(0, total - 300))} y={padY} width={x(total) - x(Math.max(0, total - 300))} height={H - 2 * padY} fill="none" stroke={MUTED} strokeDasharray="1 2" />
        <line x1={padL} x2={W - 4} y1={H / 2} y2={H / 2} stroke={GRID} strokeWidth="1.2" />
        {[1200, ...Array.from({ length: Math.max(0, (timeline.periods || 2) - 2) }, (_, i) => 2400 + 300 * i)].map((s) =>
            <line key={s} x1={x(s)} x2={x(s)} y1={padY} y2={H - padY} stroke={MUTED} strokeDasharray="2 3" />)}
        <path d={pts.map(([s, m], i) => `${i ? "L" : "M"}${x(s).toFixed(1)},${y(m).toFixed(1)}`).join(" ")} fill="none" stroke={INK} strokeWidth="1.6" />
        <text x="2" y={padY + 8} fontSize="9" fill={MUTED}>{`+${peak}`}</text>
        <text x="2" y={H - padY} fontSize="9" fill={MUTED}>{`-${peak}`}</text>
        <text x={padL + 4} y={padY + 9} fontSize="9" fill={MUTED}>{us} ahead</text>
        <text x={padL + 4} y={H - padY - 2} fontSize="9" fill={MUTED}>{them} ahead</text>
        <text x={x(total) - 3} y={H - padY - 2} fontSize="8" textAnchor="end" fill={MUTED}>final 5:00</text>
    </svg>;
}

/** Comparison rows with two inline bars; ``better`` marks which way wins (null: neither). Rows in ``highlight`` carry a marker. */
function Compare({ rows, us, them, highlight }) {
    return <table className="w-full text-[10px] leading-[14px]">
        <thead><tr className="text-slate-500"><th className="pb-0.5 text-left font-medium" /><th className="w-[31%] pb-0.5 text-right font-medium" style={{ color: US }}>{us}</th><th className="w-[31%] pb-0.5 text-right font-medium" style={{ color: THEM }}>{them}</th></tr></thead>
        <tbody>{rows.filter((r) => r.a != null || r.b != null).map((r) => {
            const top = Math.max(Math.abs(Number(r.a) || 0), Math.abs(Number(r.b) || 0), 0.0001);
            const win = r.better === "lower" ? (r.a < r.b ? "a" : r.b < r.a ? "b" : null) : r.better === null ? null : (r.a > r.b ? "a" : r.b > r.a ? "b" : null);
            const marked = highlight?.has(r.label);
            const cell = (v, text, color, side) => <td className="py-[1px]"><div className="flex items-center justify-end gap-1">
                <span className={`tabular-nums ${win === side ? "font-semibold text-slate-100" : "text-slate-300"}`}>{text ?? v}</span>
                <span className="inline-block h-[6px] rounded-sm" style={{ width: `${Math.max(2, (Math.abs(Number(v) || 0) / top) * 30)}px`, background: color }} />
            </div></td>;
            return <tr key={r.label} className="border-t border-line" style={marked ? { background: "color-mix(in srgb, var(--color-caution) 14%, transparent)" } : undefined}>
                <td className={`whitespace-nowrap py-[1px] pr-1 ${marked ? "font-semibold text-slate-100" : "text-slate-300"}`}>{marked ? "▸ " : ""}{r.label}</td>{cell(r.a, r.aText, US, "a")}{cell(r.b, r.bText, THEM, "b")}</tr>;
        })}</tbody>
    </table>;
}

const HALF = 92;

/** A diverging bar: right and blue for the chapter's team, left and orange against it. */
function LedgerBar({ value, peak, strong, colors }) {
    const width = (Math.abs(value) / peak) * HALF;
    return <div className="relative h-[9px]" style={{ width: HALF * 2 }}>
        <span className="absolute top-0 h-full w-px bg-[var(--color-line-strong)]" style={{ left: HALF }} />
        <span className="absolute top-[1px] h-[7px] rounded-sm" style={{ background: value >= 0 ? colors[0] : colors[1], opacity: strong ? 1 : 0.85,
            width: Math.max(1, width), left: value >= 0 ? HALF : HALF - width }} />
    </div>;
}

/** The final margin as four bars that add up to it. */
function Ledger({ ledger, us, colors = [US, THEM] }) {
    if (!ledger) return null;
    const peak = Math.max(4, ...ledger.parts.map((p) => Math.abs(p.points || 0)), Math.abs(ledger.margin));
    return <div className="rounded-md px-2 py-1 ring-1 ring-line">
        <p className="mb-0.5 text-[9px] font-semibold uppercase tracking-[0.06em] text-slate-500">Margin ledger · points, {us} side · parts add up to the final margin</p>
        <table className="w-full text-[10px] leading-[14px]"><tbody>
            {ledger.parts.map((p) => <tr key={p.key}>
                <td className="w-[118px] whitespace-nowrap text-slate-300">{p.label}</td>
                <td className="w-[190px]"><LedgerBar value={p.points || 0} peak={peak} colors={colors} /></td>
                <td className="w-[36px] text-right font-semibold tabular-nums text-slate-100">{signed(p.points, 1)}</td>
                <td className="pl-2 text-[9px] text-slate-500">{p.detail}</td>
            </tr>)}
            <tr className="border-t border-line">
                <td className="font-semibold text-slate-100">Final margin</td>
                <td><LedgerBar value={ledger.margin} peak={peak} strong colors={colors} /></td>
                <td className="text-right font-semibold tabular-nums text-slate-100">{signed(ledger.margin)}</td>
                <td className="pl-2 text-[9px] text-slate-500">{ledger.chances.us} vs {ledger.chances.them} scoring chances (FGA + 0.44 FTA)</td>
            </tr>
        </tbody></table>
    </div>;
}

function KeyCards({ keys }) {
    if (!keys.length) return null;
    return <div className={`grid gap-1.5 ${keys.length >= 4 ? "grid-cols-4" : keys.length === 3 ? "grid-cols-3" : "grid-cols-2"}`}>
        {keys.map((key, i) => <div key={key.key} className="rounded-md px-2 py-1 ring-1 ring-line" style={{ boxShadow: `inset 3px 0 0 ${key.points >= 0 ? POS : NEG}` }}>
            <div className="flex items-baseline justify-between gap-1">
                <p className="text-[13px] font-semibold leading-5 text-slate-100 print:text-[10px] print:leading-[13px]">{i + 1}. {key.title}</p>
                <span className="shrink-0 text-[11px] font-semibold tabular-nums" style={{ color: key.points >= 0 ? POS : NEG }}>{signed(key.points)}</span>
            </div>
            <p className="mt-0.5 text-[8.5px] leading-[11px] text-slate-400">{key.detail}</p>
        </div>)}
    </div>;
}

function Rotation({ store, team, color, marked }) {
    const onoff = Object.fromEntries((store.tables?.lineups?.[team]?.onoff || []).map((r) => [r.player, r.on?.plus_minus]));
    const rows = [...(store.tables?.players?.[team] || [])].sort((a, b) => (b.minutes || 0) - (a.minutes || 0)).slice(0, 7);
    return <table className="w-full text-[10px] leading-[14px]">
        <thead><tr className="text-slate-500"><th className="text-left font-semibold" style={{ color }}>{team}</th><th className="text-right font-medium">MIN</th><th className="text-right font-medium">PTS</th><th className="text-right font-medium">R-A</th><th className="text-right font-medium">GmSc</th><th className="text-right font-medium">vs avg</th><th className="text-right font-medium">+/-</th></tr></thead>
        <tbody>{rows.map((r) => {
            const diff = r.season_game_score == null ? null : r.game_score - r.season_game_score;
            return <tr key={r.player} className="border-t border-line">
                <td className={`max-w-[1.5in] truncate pr-1 ${marked.has(r.player) ? "font-semibold text-slate-100" : "text-slate-200"}`}>{marked.has(r.player) ? "▸ " : ""}{r.player}{r.starter ? "*" : ""}</td>
                <td className="text-right tabular-nums text-slate-300">{whole(r.minutes)}</td>
                <td className="text-right tabular-nums text-slate-200">{whole(r.points)}</td>
                <td className="text-right tabular-nums text-slate-400">{whole(r.rebounds)}-{whole(r.assists)}</td>
                <td className="text-right tabular-nums text-slate-300">{one(r.game_score)}</td>
                <td className="text-right tabular-nums" style={{ color: diff == null ? MUTED : diff >= 6 ? POS : diff <= -6 ? NEG : "var(--color-slate-400)" }}>{diff == null ? "—" : signed(diff, 1)}</td>
                <td className="text-right tabular-nums text-slate-300">{onoff[r.player] == null ? "—" : signed(onoff[r.player])}</td>
            </tr>;
        })}</tbody>
    </table>;
}

const SUFFIX = /^(jr\.?|sr\.?|ii|iii|iv|v)$/i;
const lastName = (name) => String(name).split(/\s+/).filter((part) => part && !SUFFIX.test(part)).at(-1) || name;

const ZONES = [["rim", "Rim"], ["short_mid", "Short mid"], ["long_two", "Long two"], ["corner_three", "Corner 3"], ["above_break_three", "Above-break 3"]];

function Module({ title, note, children }) {
    return <div className="mb-2 break-inside-avoid">
        <p className="mb-0.5 text-[10.5px] font-semibold text-slate-200">{title}{note && <span className="font-normal text-slate-500"> · {note}</span>}</p>
        {children}
    </div>;
}

/** The story block on its own, for the on-screen booklet above the full Analytics report. */
export function GameStoryPanel({ store, us }) {
    if (!store?.teams || !store.tables?.teams?.[us]) return null;
    const story = gameStory(store, us);
    return <div className="flex flex-col gap-1.5 rounded-lg p-3 ring-1 ring-line">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-slate-400">
            {story.types.map((type) => <span key={type} className="rounded-full px-1.5 font-semibold text-slate-100 ring-1 ring-line-strong">{type}</span>)}
            {story.context.map((item) => <span key={item}>{item}</span>)}
        </div>
        <p className="text-[14px] font-semibold leading-5 text-slate-100">{story.headline}</p>
        {/* On screen the full report below colors teams by side (away blue, home orange), so the ledger does too. */}
        <Ledger ledger={story.ledger} us={us} colors={store.teams.away === us ? [US, THEM] : [THEM, US]} />
        <KeyCards keys={story.keys} />
    </div>;
}

/** One game on one page, from ``us`` (the chapter's team) perspective. */
export default function GameSheet({ store, report, us, title, result, watch, winProbability }) {
    const story = gameStory(store, us);
    const { them, highlight } = story;
    const t = store.tables?.teams || {}, a = t[us] || {}, b = t[them] || {};
    const ppp = (team, key) => metric(store, "index.possession_value", team)?.value?.[key]?.ppp;
    const val = (group, team, key) => metric(store, group, team)?.value?.[key];
    const zone = (team, key) => (store.metrics || []).find((m) => m.group === "shots.zone_pct" && m.team === team && m.value?.zone === key)?.value;
    const mix = (team, key) => metric(store, "shots.zone_mix", team)?.value?.[key];
    const lateLine = (team) => metric(store, "late.team", team)?.value;
    const lateBy = (team) => Object.entries(metric(store, "late.players", team)?.value || {}).filter(([, v]) => v.points || v.fga || v.fta || v.tov)
        .sort((x, y) => y[1].points - x[1].points).slice(0, 3);
    const closing = (team) => metric(store, "lineups.closing", team)?.value;
    const runs = (store.tables?.timeline?.events || []).filter((e) => e.kind === "run");
    const droughts = (store.tables?.timeline?.events || []).filter((e) => e.kind === "drought");
    const notes = report?.scout_notes;
    const march = notes?.teams?.find((row) => row.team === us)?.sections?.find((s) => s.key === "march")?.paragraphs || [];
    // Closing notes skip what the page already says: the decisive moment is in "How it broke open", dependency is on page two.
    const fallback = [story.modules.includes("runs") ? null : "shape.decisive", "runs.wp_swings"].filter(Boolean).map((g) => metric(store, g)?.text).filter(Boolean);
    const players = new Set(story.keys.map((key) => key.player).filter(Boolean));
    const halves = metric(store, "shape.halves")?.value || {};
    const leads = metric(store, "shape.leads")?.value || {};
    const pace = metric(store, "pace.tempo")?.value;
    // Row labels repeat across tables ("FT"), so the late table is only marked when the late game itself is a top key.
    const lateHighlight = story.keys.slice(0, 3).some((key) => key.key === "late") ? new Set(["Points"]) : null;
    const perPoss = (x) => (x.possessions ? x.points / x.possessions : null);

    const modules = {
        factors: <Module key="factors" title="Possession battles" note="↓ lower wins · ▸ decided it">
            <Compare us={us} them={them} highlight={highlight} rows={[
                { label: "Points per poss.", a: perPoss(a), b: perPoss(b), aText: two(perPoss(a)), bText: two(perPoss(b)) },
                { label: "eFG%", a: a.efg, b: b.efg, aText: one(a.efg), bText: one(b.efg) },
                { label: "TO% ↓", a: a.tov, b: b.tov, better: "lower", aText: one(a.tov), bText: one(b.tov) },
                { label: "Turnovers ↓", a: a.tov_count, b: b.tov_count, better: "lower" },
                { label: "Points off turnovers", a: val("poss.turnovers", them, "points_off"), b: val("poss.turnovers", us, "points_off") },
                { label: "OREB%", a: a.orb, b: b.orb, aText: one(a.orb), bText: one(b.orb) },
                { label: "Second-chance pts", a: val("shots.putbacks", us, "second_chance_points"), b: val("shots.putbacks", them, "second_chance_points") },
                { label: "FT rate", a: a.ftr, b: b.ftr, aText: one(a.ftr), bText: one(b.ftr) },
                { label: "FT", a: a.ftm, b: b.ftm, aText: split(a.ftm, a.fta), bText: split(b.ftm, b.fta) },
                { label: "Transition pts", a: val("shots.transition", us, "points"), b: val("shots.transition", them, "points") },
                { label: "PPP first half", a: ppp(us, "first half"), b: ppp(them, "first half"), aText: two(ppp(us, "first half")), bText: two(ppp(them, "first half")) },
                { label: "PPP second half", a: ppp(us, "second half"), b: ppp(them, "second half"), aText: two(ppp(us, "second half")), bText: two(ppp(them, "second half")) },
                { label: "Assists", a: a.ast, b: b.ast },
            ]} />
        </Module>,
        shots: <Module key="shots" title="Shot profile" note="share of attempts · makes">
            <Compare us={us} them={them} highlight={highlight} rows={ZONES.map(([key, label]) => ({
                label, better: null, a: mix(us, key)?.share, b: mix(them, key)?.share,
                aText: mix(us, key) ? `${whole(mix(us, key).share)}% · ${zone(us, key) ? split(zone(us, key).made, zone(us, key).attempts) : "0-0"}` : null,
                bText: mix(them, key) ? `${whole(mix(them, key).share)}% · ${zone(them, key) ? split(zone(them, key).made, zone(them, key).attempts) : "0-0"}` : null }))
                .concat([
                    { label: "3PT", a: a.fg3m, b: b.fg3m, aText: split(a.fg3m, a.fg3a), bText: split(b.fg3m, b.fg3a) },
                    { label: "Paint points", a: val("shots.three_rate", us, "paint_points"), b: val("shots.three_rate", them, "paint_points") },
                ])} />
        </Module>,
        late: <Module key="late" title="Final five minutes" note={story.lateEntering != null ? `entered ${story.lateEntering > 0 ? `up ${story.lateEntering}` : story.lateEntering < 0 ? `down ${-story.lateEntering}` : "tied"}` : null}>
            <Compare us={us} them={them} highlight={lateHighlight} rows={[
                { label: "Points", a: lateLine(us)?.points, b: lateLine(them)?.points },
                { label: "FG", a: lateLine(us)?.fgm, b: lateLine(them)?.fgm, aText: split(lateLine(us)?.fgm, lateLine(us)?.fga), bText: split(lateLine(them)?.fgm, lateLine(them)?.fga) },
                { label: "FT", a: lateLine(us)?.ftm, b: lateLine(them)?.ftm, aText: split(lateLine(us)?.ftm, lateLine(us)?.fta), bText: split(lateLine(them)?.ftm, lateLine(them)?.fta) },
                { label: "Turnovers ↓", a: lateLine(us)?.turnovers, b: lateLine(them)?.turnovers, better: "lower" },
            ]} />
            <div className="mt-1 grid grid-cols-2 gap-2 text-[9.5px] leading-[13px] text-slate-300">
                {[[us, US], [them, THEM]].map(([team, color]) => <div key={team}>
                    <p className="font-semibold" style={{ color }}>{team} late</p>
                    {lateBy(team).map(([name, v]) => <p key={name}>{lastName(name)} {v.points} pts{v.fga ? ` · ${v.fgm}-${v.fga} FG` : ""}{v.fta ? ` · ${v.ftm}-${v.fta} FT` : ""}{v.tov ? ` · ${v.tov} TO` : ""}</p>)}
                    {closing(team) && <p className="text-slate-500">Closing five {signed(closing(team).plus_minus)} in {one(closing(team).game_minutes)} min</p>}
                </div>)}
            </div>
        </Module>,
        runs: <Module key="runs" title="How it broke open" note={halves.halftime ? `half ${halves.halftime[us]}-${halves.halftime[them]}` : null}>
            <div className="text-[13px] leading-5 text-slate-200 print:text-[10px] print:leading-[14px]">
                {metric(store, "shape.decisive")?.text && <p className="mb-0.5 text-slate-200">{metric(store, "shape.decisive").text}.</p>}
                {runs.length > 0 && <p><span className="font-semibold text-slate-200">Runs: </span>{runs.slice(0, 5).map((r) => r.label).join(" · ")}</p>}
                {droughts.length > 0 && <p><span className="font-semibold text-slate-200">Droughts: </span>{droughts.slice(0, 3).map((d) => d.label).join(" · ")}</p>}
                {leads.largest && <p><span className="font-semibold text-slate-200">Largest leads: </span>{us} {leads.largest[us] ?? 0} · {them} {leads.largest[them] ?? 0} · {leads.lead_changes ?? 0} lead changes</p>}
                {pace && <p><span className="font-semibold text-slate-200">Pace: </span>{one(pace.pace)} possessions{pace.tempo ? ` (usual ${one(pace.tempo[us])} · ${one(pace.tempo[them])})` : ""}</p>}
            </div>
        </Module>,
    };

    return <section className="book-sheet booklet-page flex flex-col gap-1.5">
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1">
            <h3 className="text-[15px] font-semibold text-slate-100">{us} · {title}</h3>
            {result && <span className="text-[14px] font-semibold tabular-nums" style={{ color: story.won ? POS : NEG }}>{result}</span>}
        </div>
        <div className="-mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[9.5px] text-slate-400">
            {story.types.map((type) => <span key={type} className="rounded-full px-1.5 py-[0.5px] font-semibold text-slate-100 ring-1 ring-line-strong">{type}</span>)}
            {story.context.map((item) => <span key={item}>{item}</span>)}
            {watchLine(watch) && <span className="text-slate-500">{watchLine(watch)}</span>}
        </div>
        <p className="text-[12.5px] font-semibold leading-[17px] text-slate-100">{story.headline}</p>
        <Ledger ledger={story.ledger} us={us} />
        <KeyCards keys={story.keys} />
        {story.pattern.length > 0 && <p className="text-[9.5px] text-slate-400"><span className="font-semibold text-slate-200">Against {us}’s own season: </span>
            {story.pattern.map((row) => `${row.measure} ${one(row.game)} vs ${one(row.season)} (${signed(row.z, 1)}σ)`).join(" · ")}</p>}
        {/* Win probability tells the margin chart's story with the stakes attached; the margin chart stays when no forecast is on file. */}
        {winProbability ? <WinProbabilityChart series={winProbability} us={us} compact /> : <Margin store={store} us={us} them={them} />}
        {/* The possession table is the tallest section, so it takes one column and the others stack in the other, most important first.
            Whichever column holds the game's most important section goes on the left. */}
        <div className="grid grid-cols-2 gap-4">
            {story.modules[0] === "factors"
                ? <><div>{modules.factors}</div><div>{story.modules.filter((key) => key !== "factors").map((key) => modules[key])}</div></>
                : <><div>{story.modules.filter((key) => key !== "factors").map((key) => modules[key])}</div><div>{modules.factors}</div></>}
        </div>
        <div className="grid grid-cols-2 gap-4">
            <Rotation store={store} team={us} color={US} marked={players} />
            <Rotation store={store} team={them} color={THEM} marked={players} />
        </div>
        {(report?.summary?.text || march.length > 0 || fallback.length > 0) && <div className="border-t border-line pt-1 text-[13px] leading-5 text-slate-200 print:text-[10px] print:leading-[14px]">
            {report?.summary?.text && <p className="mb-0.5">{report.summary.text}</p>}
            {(march.length ? march.map((p) => p.text) : fallback).slice(0, 2).map((text, i) => <p key={i} className="mb-0.5">{march.length ? "▸ " : ""}{text}</p>)}
        </div>}
    </section>;
}
