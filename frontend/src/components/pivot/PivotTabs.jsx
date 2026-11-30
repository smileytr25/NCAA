import { useMemo, useState } from "react";
import {
    AlertTriangle, ArrowLeftRight, Award, BarChart3, Flag, Flame, Gauge, KeyRound, MapPin, Snowflake, Sparkles, Target, Timer, TrendingUp, Zap,
} from "lucide-react";
import { Segmented } from "../ui";
import { FILTERS, buildTimeline } from "../../lib/pivotTimeline";
import { boxScore, SIDE_COLOR, stamp, teamStats } from "../../lib/pivotStats";

const KIND = {
    tipoff: { Icon: Sparkles, label: "Tipoff" },
    keys: { Icon: KeyRound, label: "Keys to the game" },
    setting: { Icon: MapPin, label: "The setting" },
    insight: { Icon: BarChart3, label: "Analytics" },
    run: { Icon: Flame, label: "Run" },
    swing: { Icon: TrendingUp, label: "Swing" },
    milestone: { Icon: Award, label: "Scoring" },
    double_double: { Icon: Award, label: "Double-double" },
    hot: { Icon: Zap, label: "Hot hand" },
    threes: { Icon: Target, label: "Threes" },
    drought: { Icon: Snowflake, label: "Drought over" },
    lead_size: { Icon: TrendingUp, label: "Biggest lead" },
    bonus: { Icon: Gauge, label: "Bonus" },
    break: { Icon: Timer, label: "Timeout" },
    fouls: { Icon: AlertTriangle, label: "Fouls" },
    lead: { Icon: ArrowLeftRight, label: "Lead change" },
    tie: { Icon: ArrowLeftRight, label: "Tied" },
    period: { Icon: Flag, label: "Break" },
    final: { Icon: Flag, label: "Final" },
};

const percent = (value, digits = 0) => (value == null ? "–" : `${(value * 100).toFixed(digits)}%`);
const mmss = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.round(seconds % 60)).padStart(2, "0")}`;
const abbr = (feed, side) => feed.teams?.[side]?.abbreviation || feed.teams?.[side]?.name || side;

// --- Feed -------------------------------------------------------------------------------------------------------

// Analytics notes say what they measure.
const TOPIC = {
    bio: "Background", trend: "Then and now", rank: "Rankings", average: "Against the average",
    three: "Shooting", corner: "Corner threes", ft: "Free throws", ftr: "Free throws", tov: "Turnovers", orb: "Offensive glass", rim: "At the rim",
    player: "Efficiency", assists: "Ball movement", run: "Run breakdown", half: "Half in review",
    lineup: "Lineup", share: "Carrying the load", streak: "Streak", pace: "Pace",
};

function Comment({ comment, fresh }) {
    const { Icon } = KIND[comment.kind] || KIND.break;
    const label = (comment.kind === "insight" && TOPIC[comment.topic]) || (KIND[comment.kind] || KIND.break).label;
    return <div className={`pivot-comment rounded-xl bg-white/[0.04] px-3.5 py-3 ${fresh ? "pivot-comment-fresh" : ""}`}>
        <p className="flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
            <Icon aria-hidden="true" size={12} style={{ color: comment.side ? SIDE_COLOR[comment.side] : "var(--color-accent)" }} />
            <span>{label}</span><span aria-hidden="true">·</span><span className="tabular-nums">{stamp(comment)}</span>
        </p>
        <p className={`mt-1 text-[14px] leading-[1.45] text-slate-100 ${comment.items ? "font-semibold" : ""}`}>{comment.text}</p>
        {comment.items && <ul className="mt-1.5 space-y-1.5">{comment.items.map((item) => <li key={item} className="flex gap-2 text-[13px] leading-[1.45] text-slate-200">
            <span aria-hidden="true" className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: comment.side ? SIDE_COLOR[comment.side] : "var(--color-accent)" }} />{item}
        </li>)}</ul>}
    </div>;
}

function PlayRow({ play }) {
    // The win-probability move, for the team that scored.
    const gain = play.scoring && play.move ? (play.side === "home" ? -play.move : play.move) : 0;
    return <li className="flex gap-2.5 py-2 text-[12.5px] leading-5">
        <span className="w-[60px] shrink-0 whitespace-nowrap tabular-nums text-slate-500">{stamp(play)}</span>
        <span aria-hidden="true" className="mt-1.5 h-2 w-2 shrink-0 rounded-full" style={{ background: play.side ? SIDE_COLOR[play.side] : "var(--color-line-strong)" }} />
        <span className="min-w-0 flex-1">
            <span className={`block ${play.scoring ? "font-medium text-slate-100" : "text-slate-400"}`}>{play.text}</span>
            {play.context && <span className="block text-[11.5px] text-slate-500">{play.context}</span>}
        </span>
        {play.scoring && <span className="shrink-0 text-right tabular-nums">
            <span className="block text-slate-200">{play.a}–{play.h}</span>
            {Math.abs(gain) >= 0.01 && <span className="block text-[11px] text-slate-500">{gain > 0 ? "+" : "−"}{Math.round(Math.abs(gain) * 100)}% WP</span>}
        </span>}
    </li>;
}

/** Substitutions made at one stoppage: per team, who came in and who went out. */
function SubsRow({ row, feed }) {
    return <li className="flex gap-2.5 py-1.5 text-[12px] leading-5">
        <span className="w-[60px] shrink-0 whitespace-nowrap tabular-nums text-slate-500">{stamp(row)}</span>
        <ArrowLeftRight aria-hidden="true" size={11} className="mt-1 shrink-0 text-slate-500" />
        <span className="min-w-0 flex-1 text-slate-400">
            {["away", "home", "other"].filter((side) => row.teams[side]).map((side) => <span key={side} className="block">
                {side !== "other" && <span className="font-medium" style={{ color: SIDE_COLOR[side] }}>{abbr(feed, side)} </span>}
                {row.teams[side].in.length > 0 && <>in <span className="text-slate-300">{row.teams[side].in.join(", ")}</span></>}
                {row.teams[side].in.length > 0 && row.teams[side].out.length > 0 && <span aria-hidden="true"> · </span>}
                {row.teams[side].out.length > 0 && <>out <span className="text-slate-300">{row.teams[side].out.join(", ")}</span></>}
            </span>)}
        </span>
    </li>;
}

/** Before tipoff, when there's no feed yet: Pivot's keys to the game. */
export function PregameKeys({ comments }) {
    return <ol className="space-y-2">{comments.map((comment) => <li key={comment.id}><Comment comment={comment} /></li>)}</ol>;
}

/** Plays and Pivot's comments in one stream, newest first. */
/** ``compact`` (the TV panel): no filter, which no remote can reach, and only the newest rows that fit. */
export function LiveTab({ feed, upto, shown, fresh, emptyText, compact = false }) {
    const [filter, setFilter] = useState("all");
    const all = useMemo(() => buildTimeline(feed.events, upto, shown, feed.roster, feed.season, filter),
        [feed.events, feed.roster, feed.season, upto, shown, filter]);
    const rows = compact ? all.slice(0, 18) : all;
    return <div>
        {!compact && <Segmented options={FILTERS} value={filter} onChange={setFilter} label="What to show" size="sm" className="mb-2" />}
        {!rows.length ? <p className="mt-8 text-center text-[13px] leading-6 text-slate-500">{emptyText}</p>
            : <ol aria-live="polite" className="divide-y divide-line">{rows.map((row) => row.type === "comment"
                ? <li key={row.id} className="py-2"><Comment comment={row} fresh={fresh.has(row.id)} /></li>
                : row.type === "subs" ? <SubsRow key={row.id} row={row} feed={feed} />
                    : <PlayRow key={row.id} play={row} />)}</ol>}
    </div>;
}

// --- Team -------------------------------------------------------------------------------------------------------

function Compare({ label, away, home, awayValue, homeValue, lowerIsBetter = false, hint }) {
    const total = (awayValue ?? 0) + (homeValue ?? 0);
    const share = total > 0 ? (awayValue ?? 0) / total : 0.5;
    const leader = awayValue == null || homeValue == null || awayValue === homeValue ? null
        : (awayValue > homeValue) !== lowerIsBetter ? "away" : "home";
    return <div className="py-1.5" title={hint}>
        <div className="flex items-baseline text-[12.5px]">
            <span className={`w-[96px] shrink-0 whitespace-nowrap tabular-nums ${leader === "away" ? "font-semibold text-slate-100" : "text-slate-400"}`}>{away}</span>
            <span className="min-w-0 flex-1 truncate text-center text-[11.5px] text-slate-500">{label}</span>
            <span className={`w-[96px] shrink-0 whitespace-nowrap text-right tabular-nums ${leader === "home" ? "font-semibold text-slate-100" : "text-slate-400"}`}>{home}</span>
        </div>
        <div className="mt-1 flex h-1 overflow-hidden rounded-full bg-white/[0.05]">
            <span style={{ width: `${share * 100}%`, background: SIDE_COLOR.away, opacity: 0.75 }} />
            <span className="flex-1" style={{ background: SIDE_COLOR.home, opacity: 0.75 }} />
        </div>
    </div>;
}

function Section({ title, children }) {
    return <section className="mt-4 first:mt-0">
        <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</h3>
        {children}
    </section>;
}

export function TeamTab({ feed, upto }) {
    const stats = useMemo(() => teamStats(feed.events, upto), [feed.events, upto]);
    const { away: A, home: H } = stats.teams;
    const made = (team, m, a) => `${team[m]}-${team[a]}`;
    const row = (label, pick, format = (v) => v, options = {}) =>
        <Compare label={label} away={format(pick(A), A)} home={format(pick(H), H)} awayValue={pick(A)} homeValue={pick(H)} {...options} />;
    return <div>
        <div className="mb-3 flex justify-between text-[11px] font-semibold uppercase tracking-wide">
            <span style={{ color: SIDE_COLOR.away }}>{abbr(feed, "away")}</span>
            <span style={{ color: SIDE_COLOR.home }}>{abbr(feed, "home")}</span>
        </div>
        <Section title="Shooting">
            {row("Field goals", (t) => t.fgPct, (v, t) => `${made(t, "fgm", "fga")} · ${percent(v)}`)}
            {row("Threes", (t) => t.tpPct, (v, t) => `${made(t, "tpm", "tpa")} · ${percent(v)}`)}
            {row("Free throws", (t) => t.ftPct, (v, t) => `${made(t, "ftm", "fta")} · ${percent(v)}`)}
            {row("Effective FG%", (t) => t.efg, (v) => percent(v, 1), { hint: "Field-goal percentage with threes worth 1.5 makes" })}
            {row("Points at the rim", (t) => t.rim, (v, t) => `${v} · ${t.rimA} att`, { hint: "Layups, dunks and tip-ins" })}
        </Section>
        <Section title="Possessions">
            {row("Points per 100", (t) => t.ppp, (v) => (v == null ? "–" : (v * 100).toFixed(0)), { hint: "Points per 100 possessions (estimated)" })}
            {row("Turnovers", (t) => t.to, (v, t) => `${v} · ${percent(t.toPct)}`, { lowerIsBetter: true, hint: "Share of possessions ending in a turnover" })}
            {row("Points off turnovers", (t) => t.pot)}
            {row("Offensive rebounds", (t) => t.oreb, (v, t) => `${v} · ${percent(t.orebPct)}`, { hint: "Share of its own misses each team got back" })}
            {row("Second-chance points", (t) => t.sc)}
            {row("Rebounds", (t) => t.reb)}
            {row("Free-throw rate", (t) => t.ftRate, (v) => (v == null ? "–" : v.toFixed(2)), { hint: "Free-throw attempts per field-goal attempt" })}
        </Section>
        <Section title="Playmaking and defense">
            {row("Assists", (t) => t.ast)}
            {row("Steals", (t) => t.stl)}
            {row("Blocks", (t) => t.blk)}
        </Section>
        <Section title="Game flow">
            {row("Largest lead", (t) => t.largest)}
            {row("Time leading", (t) => t.led, (v) => mmss(v))}
            {row("Team fouls this half", (t) => t.fouls, (v) => String(v), { lowerIsBetter: true })}
            <p className="mt-2 text-[12px] leading-5 text-slate-400">
                {stats.lead.changes} lead change{stats.lead.changes === 1 ? "" : "s"}, {stats.lead.ties} tie{stats.lead.ties === 1 ? "" : "s"}.
                {" "}About {Math.round(stats.possessions)} possessions each{stats.pace ? `, a pace of ${Math.round(stats.pace)} per 40 minutes` : ""}.
                {["away", "home"].map((side) => stats.teams[side].bonus && <span key={side}> {abbr(feed, side)} is in the {stats.teams[side].bonus === "double" ? "double bonus" : "bonus"}.</span>)}
            </p>
        </Section>
    </div>;
}

// --- Box --------------------------------------------------------------------------------------------------------

const COLUMNS = [["pts", "PTS"], ["reb", "REB"], ["ast", "AST"], ["fg", "FG"], ["three", "3PT"], ["ft", "FT"], ["stl", "STL"], ["blk", "BLK"], ["to", "TO"], ["pf", "PF"]];

export function BoxTab({ feed, upto }) {
    const box = useMemo(() => boxScore(feed.events, upto, feed.roster), [feed.events, feed.roster, upto]);
    const cell = (row, key) => (key === "fg" ? `${row.fgm}-${row.fga}` : key === "three" ? `${row.tpm}-${row.tpa}` : key === "ft" ? `${row.ftm}-${row.fta}` : row[key]);
    return <div className="space-y-5">{["away", "home"].map((side) => <section key={side}>
        <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide" style={{ color: SIDE_COLOR[side] }}>{feed.teams?.[side]?.name || side}</h3>
        {!box[side].length ? <p className="text-[12px] text-slate-500">Nobody has a stat yet.</p>
            : <div className="-mx-1 overflow-x-auto"><table className="w-full min-w-[420px] text-[12px] tabular-nums">
                <thead><tr className="text-[10.5px] text-slate-500">
                    <th className="sticky left-0 bg-canvas px-1 py-1 text-left font-medium">Player</th>
                    {COLUMNS.map(([key, label]) => <th key={key} className="px-1 py-1 text-right font-medium">{label}</th>)}
                </tr></thead>
                <tbody>{box[side].map((row) => <tr key={row.id} className="border-t border-line">
                    <td className="sticky left-0 max-w-[110px] truncate bg-canvas px-1 py-1.5 text-slate-200">{row.short || row.name}</td>
                    {COLUMNS.map(([key]) => <td key={key} className={`px-1 py-1.5 text-right ${key === "pts" ? "font-semibold text-slate-100" : key === "pf" && row.pf >= 4 ? "text-negative" : "text-slate-400"}`}>{cell(row, key)}</td>)}
                </tr>)}</tbody>
            </table></div>}
    </section>)}</div>;
}

// --- Status chips (under the scoreboard) ------------------------------------------------------------------------

export function StatusChips({ feed, upto }) {
    const stats = useMemo(() => teamStats(feed.events, upto), [feed.events, upto]);
    const chips = [];
    if (stats.run) chips.push({ key: "run", side: stats.run.side, text: `${abbr(feed, stats.run.side)} ${stats.run.points}-0 run` });
    for (const side of ["away", "home"]) {
        const bonus = stats.teams[side].bonus;
        if (bonus) chips.push({ key: `bonus-${side}`, side, text: `${abbr(feed, side)} ${bonus === "double" ? "double bonus" : "in bonus"}` });
    }
    if (stats.lead.changes) chips.push({ key: "changes", text: `${stats.lead.changes} lead change${stats.lead.changes === 1 ? "" : "s"}` });
    if (!chips.length) return null;
    return <div className="mx-4 mt-2 flex flex-wrap gap-1.5">{chips.map((chip) => <span key={chip.key} className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.05] px-2.5 py-0.5 text-[11.5px] text-slate-300">
        {chip.side && <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ background: SIDE_COLOR[chip.side] }} />}{chip.text}
    </span>)}</div>;
}
