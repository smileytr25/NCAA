import { TeamMark } from "../ui";
import { teamStatRows } from "../../lib/gameCenter";

const AWAY = "var(--viz-away)";
const HOME = "var(--viz-home)";

/** Both teams' stats side by side, each row a single bar split between them (the better side's number in bold). */
export default function TeamStatsCompare({ teams, logos }) {
    const rows = teamStatRows(teams);
    if (!rows.length) return null;
    const away = teams.away, home = teams.home;
    return <section aria-labelledby="team-stats-title" className="card px-5 py-5 sm:px-6">
        <div className="mb-4 flex items-center justify-between gap-3">
            <span className="flex items-center gap-2 text-[13px] font-semibold text-slate-200"><span aria-hidden="true" className="h-2.5 w-2.5 rounded-full" style={{ background: AWAY }} /><TeamMark name={away.name} src={logos?.[away.name] || away.logo} size="h-5 w-5" />{away.abbreviation || away.name}</span>
            <h2 id="team-stats-title" className="text-[15px] font-semibold text-slate-100">Team stats</h2>
            <span className="flex items-center gap-2 text-[13px] font-semibold text-slate-200">{home.abbreviation || home.name}<TeamMark name={home.name} src={logos?.[home.name] || home.logo} size="h-5 w-5" /><span aria-hidden="true" className="h-2.5 w-2.5 rounded-full" style={{ background: HOME }} /></span>
        </div>
        <ul className="space-y-3">
            {rows.map((row) => <li key={row.key} aria-label={`${row.label}: ${away.name} ${row.awayText}, ${home.name} ${row.homeText}`}>
                <div className="flex items-baseline justify-between gap-2 text-[13px] tabular-nums">
                    <span className={row.leader === "away" ? "font-semibold text-slate-100" : "text-slate-400"}>{row.awayText}</span>
                    <span className="text-center text-[12px] text-slate-500">{row.label}</span>
                    <span className={`text-right ${row.leader === "home" ? "font-semibold text-slate-100" : "text-slate-400"}`}>{row.homeText}</span>
                </div>
                <div aria-hidden="true" className="mt-1 flex h-[5px] gap-[2px]">
                    <span className="rounded-l-full transition-[flex-grow] duration-500" style={{ flexGrow: row.awayShare, background: AWAY, opacity: row.leader === "home" ? 0.45 : 1 }} />
                    <span className="rounded-r-full transition-[flex-grow] duration-500" style={{ flexGrow: 1 - row.awayShare, background: HOME, opacity: row.leader === "away" ? 0.45 : 1 }} />
                </div>
            </li>)}
        </ul>
        <p className="mt-4 text-[11.5px] leading-4 text-slate-500">From ESPN’s live box score. Bold marks the better side; fewer is better for turnovers and fouls.</p>
    </section>;
}
