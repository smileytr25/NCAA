import { useState } from "react";
import { Flame } from "lucide-react";
import { Segmented, TeamMark } from "../ui";
import { periodLabel } from "../../lib/gameCenter";

const COLOR = { away: "var(--viz-away)", home: "var(--viz-home)" };
const STEP = 25;

/** The game's plays, newest first, grouped by period; scoring plays stand out, and new ones fade in while live. */
export default function PlayByPlay({ center, logos }) {
    const [filter, setFilter] = useState("all");
    const [shown, setShown] = useState(STEP);
    const source = center?.plays;
    const plays = source || [];
    // Plays that arrived since the last refresh animate in; the first load does not. Each new list of plays
    // remembers the one before it (adjusting state while rendering, as React recommends over reading a ref).
    const [history, setHistory] = useState({ current: source, before: null });
    if (history.current !== source) setHistory({ current: source, before: history.current ? new Set(history.current.map((play) => play.id)) : null });
    const fresh = history.before ? new Set(plays.filter((play) => !history.before.has(play.id)).map((play) => play.id)) : new Set();
    if (!plays.length) return null;
    const teams = center.teams || {};
    const list = (filter === "scoring" ? plays.filter((play) => play.scoring) : plays).slice(0, shown);
    const run = center.run && teams[center.run.side];
    const rows = [];
    list.forEach((play, i) => {
        if (i === 0 || list[i - 1].period !== play.period) rows.push({ header: play.period, key: `p${play.period}-${i}` });
        rows.push(play);
    });
    const total = filter === "scoring" ? plays.filter((play) => play.scoring).length : plays.length;

    return <section aria-labelledby="plays-title" className="card min-w-0 px-5 py-5 sm:px-6">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 id="plays-title" className="text-[15px] font-semibold text-slate-100">{center.live ? "Recent plays" : "Play-by-play"}</h2>
            <Segmented size="sm" label="Which plays" value={filter} onChange={(value) => { setFilter(value); setShown(STEP); }} options={[["all", "All plays"], ["scoring", "Scoring"]]} />
        </div>
        {run && <p className="mb-3 flex items-center gap-2 rounded-lg bg-white/[0.04] px-3 py-2 text-[13px] text-slate-200">
            <Flame aria-hidden="true" size={15} strokeWidth={2} className="text-[#ff8a82]" />
            <span><span className="font-semibold">{run.name}</span> {center.live ? "on" : "closed on"} a <span className="font-semibold tabular-nums">{center.run.points}–{center.run.against}</span> run</span>
        </p>}
        <ol aria-live={center.live ? "polite" : undefined} aria-relevant="additions" className="max-h-[560px] overflow-y-auto pr-1">
            {rows.map((row) => {
                if (row.header) return <li key={row.key} className="sticky top-0 z-[1] bg-surface pb-1 pt-2 text-[11.5px] font-medium uppercase tracking-[0.06em] text-slate-500">{periodLabel(row.header)}</li>;
                const team = row.side ? teams[row.side] : null;
                const away = teams.away, home = teams.home;
                return <li key={row.id} className={`relative flex gap-3 border-t border-line py-2 pl-3 ${fresh.has(row.id) ? "play-new" : ""}`}>
                    {row.scoring && <span aria-hidden="true" className="absolute inset-y-2 left-0 w-[3px] rounded-full" style={{ background: COLOR[row.side] }} />}
                    <span className="w-10 shrink-0 pt-px text-[12px] tabular-nums text-slate-500">{row.clock}</span>
                    <span className="mt-0.5 shrink-0">{team ? <TeamMark name={team.name} src={logos?.[team.name] || team.logo} size="h-4 w-4" /> : <span className="block h-4 w-4" />}</span>
                    <span className={`min-w-0 flex-1 text-[13px] leading-5 ${row.scoring ? "font-medium text-slate-100" : "text-slate-300"}`}>{row.text}</span>
                    <span className="shrink-0 text-right text-[12.5px] tabular-nums">
                        {row.scoring && <span className="mr-2 rounded bg-white/[0.07] px-1.5 py-px text-[11px] font-semibold text-slate-200">+{row.value}</span>}
                        <span className={row.scoring && row.side === "away" ? "font-semibold text-slate-100" : "text-slate-400"}>{row.away}</span>
                        <span className="text-slate-600">–</span>
                        <span className={row.scoring && row.side === "home" ? "font-semibold text-slate-100" : "text-slate-400"}>{row.home}</span>
                        <span className="sr-only"> ({away?.abbreviation || away?.name}–{home?.abbreviation || home?.name})</span>
                    </span>
                </li>;
            })}
        </ol>
        {shown < total && <button type="button" onClick={() => setShown((count) => count + STEP * 2)} className="btn btn-ghost btn-sm mt-3 w-full">Show earlier plays</button>}
    </section>;
}
