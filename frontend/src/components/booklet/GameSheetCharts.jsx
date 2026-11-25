import { GameScoreChart, ImpactScatter } from "../companion/AnalyticsView";
import { gameStory, metric } from "../../lib/gameStory";

/*
 * The second printed page of a game in the exported book: the player and
 * lineup charts the one-page sheet leaves out. The chapter's team is drawn in
 * the "away" (blue) slot so colors match the first page.
 */

const one = (v) => (v == null ? "—" : Number(v).toFixed(1));
const signed = (v) => (v == null ? "—" : `${v > 0 ? "+" : ""}${Math.round(v)}`);

const SUFFIX = /^(jr\.?|sr\.?|ii|iii|iv|v)$/i;
function lastName(name) {
    const parts = String(name).replaceAll(",", "").split(/\s+/).filter((part) => part && !SUFFIX.test(part));
    return parts.at(-1) || name;
}

/** Plus-minus with each player on the floor, as a readable half-width table with inline bars. */
function OnOff({ store, team, color }) {
    const rows = (store.tables?.lineups?.[team]?.onoff || []).filter((r) => r.on?.minutes >= 3).sort((a, b) => b.on.plus_minus - a.on.plus_minus);
    if (!rows.length) return null;
    const peak = Math.max(1, ...rows.map((r) => Math.abs(r.on.plus_minus)));
    return <table className="w-full text-[10px] leading-[14px]">
        <thead><tr className="text-slate-500"><th className="text-left font-semibold" style={{ color }}>{team} on the floor</th><th className="text-right font-medium">MIN</th><th className="text-right font-medium">+/-</th><th className="w-[64px]" /></tr></thead>
        <tbody>{rows.map((r) => {
            const width = (Math.abs(r.on.plus_minus) / peak) * 30;
            return <tr key={r.player} className="border-t border-line">
                <td className="pr-1 text-slate-200">{r.player}</td>
                <td className="text-right tabular-nums text-slate-300">{one(r.on.minutes)}</td>
                <td className="text-right tabular-nums text-slate-200">{signed(r.on.plus_minus)}</td>
                <td><div className="relative mx-auto h-[7px] w-[60px]"><span className="absolute top-0 h-full w-px bg-[var(--color-line-strong)]" style={{ left: 30 }} />
                    <span className="absolute top-0 h-full rounded-sm" style={{ background: color, opacity: r.on.plus_minus < 0 ? 0.5 : 1,
                        width: Math.max(1, width), left: r.on.plus_minus < 0 ? 30 - width : 30 }} /></div></td>
            </tr>;
        })}</tbody>
    </table>;
}

/** Each team's best and worst five-man units with real minutes. */
function Units({ store, team, color }) {
    const units = (store.tables?.lineups?.[team]?.units || []).filter((u) => u.minutes >= 2);
    if (!units.length) return <p className="text-[10px] text-slate-500">{team}: no lineup data that passed the checks.</p>;
    const sorted = [...units].sort((a, b) => b.plus_minus - a.plus_minus || b.minutes - a.minutes);
    const rows = [...sorted.slice(0, 3), ...sorted.slice(3).slice(-2)];
    return <table className="w-full text-[10px] leading-[14px]">
        <thead><tr className="text-slate-500"><th className="text-left font-semibold" style={{ color }}>{team} units</th><th className="text-right font-medium">MIN</th><th className="text-right font-medium">+/-</th><th className="text-right font-medium">Net/100</th></tr></thead>
        <tbody>{rows.map((u) => <tr key={u.players.join("|")} className="border-t border-line">
            <td className="pr-1 text-slate-200">{u.players.map(lastName).join(", ")}</td>
            <td className="text-right tabular-nums text-slate-300">{one(u.minutes)}</td>
            <td className="text-right tabular-nums text-slate-300">{signed(u.plus_minus)}</td>
            <td className="text-right tabular-nums text-slate-300">{signed(u.net_per_100)}</td>
        </tr>)}</tbody>
    </table>;
}

/** The people behind the result: form swings, foul trouble, each team's most important player by on/off. */
function WhoSwungIt({ store, us, them }) {
    const story = gameStory(store, us);
    const people = story.allKeys.filter((key) => key.key.startsWith("swing-") || key.key === "fouls").slice(0, 3);
    const dependency = [us, them].map((team) => [team, metric(store, "impact.dependency", team)]).filter(([, m]) => m?.text);
    if (!people.length && !dependency.length) return null;
    return <div className="grid grid-cols-3 gap-1.5">
        {people.map((key) => <div key={key.key} className="rounded-md px-2 py-1 ring-1 ring-line" style={{ boxShadow: `inset 3px 0 0 ${key.points >= 0 ? "var(--color-positive)" : "var(--color-negative)"}` }}>
            <p className="text-[10px] font-semibold leading-[13px] text-slate-100">{key.title}</p>
            <p className="text-[8.5px] leading-[11px] text-slate-400">{key.detail}</p>
        </div>)}
        {dependency.slice(0, 3 - people.length).map(([team, m]) => <div key={team} className="rounded-md px-2 py-1 ring-1 ring-line">
            <p className="text-[10px] font-semibold leading-[13px]" style={{ color: team === us ? "var(--viz-away)" : "var(--viz-home)" }}>{team} leaned on {m.value?.player}</p>
            <p className="text-[8.5px] leading-[11px] text-slate-400">{m.text}</p>
        </div>)}
    </div>;
}

export default function GameSheetCharts({ store, us, title }) {
    const them = store.teams.away === us ? store.teams.home : store.teams.away;
    const view = { ...store, teams: { away: us, home: them } };  // The chapter's team takes the blue slot.
    const impact = (store.metrics || []).filter((m) => m.group === "impact.hidden_value");
    const tags = Object.fromEntries((store.metrics || []).filter((m) => m.group === "impact.rank_vs_usage" && m.value?.tag).map((m) => [m.player, m.value.tag]));
    return <section className="book-sheet booklet-page flex flex-col gap-2">
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1">
            <h3 className="text-[15px] font-semibold text-slate-100">{us} · {title}</h3>
            <span className="text-[12px] text-slate-500">Players and lineups</span>
        </div>
        <WhoSwungIt store={store} us={us} them={them} />
        <GameScoreChart store={view} />
        <ImpactScatter metrics={impact} away={us} home={them} tags={tags} />
        <div className="grid grid-cols-2 gap-4">
            <OnOff store={store} team={us} color="var(--viz-away)" />
            <OnOff store={store} team={them} color="var(--viz-home)" />
        </div>
        <div className="grid grid-cols-2 gap-4">
            <Units store={store} team={us} color="var(--viz-away)" />
            <Units store={store} team={them} color="var(--viz-home)" />
        </div>
    </section>;
}
