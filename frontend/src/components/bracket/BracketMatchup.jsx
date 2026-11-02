import { Link } from "react-router-dom";
import { TeamMark } from "../ui";
import { formatDate, formatNumber } from "../../lib/api";

export default function BracketMatchup({ game, projected = false }) {
    const contents = <>
        <div className="flex justify-between gap-3 border-b border-white/5 px-3 py-2 text-[10px] uppercase tracking-wider text-slate-500"><span>{projected ? "Model projection" : game.played ? "Final" : "Upcoming"}</span><span>{game.date ? formatDate(game.date) : "Neutral site"}</span></div>
        <div className="divide-y divide-white/5">{game.teams.map((team, i) => {
            const won = game.winner?.team === team.team;
            return <div key={`${team.team}-${i}`} className={`flex items-center gap-2 px-3 py-3 ${won ? "bg-[#e4ba73]/[0.07]" : ""}`}><span className="w-4 shrink-0 text-[11px] tabular-nums text-slate-500">{team.seed ?? "—"}</span><TeamMark name={team.team} src={team.logo_url} size="h-6 w-6" /><span className={`min-w-0 flex-1 truncate text-xs ${won ? "font-semibold text-white" : "text-slate-400"}`} title={team.team}>{team.team}</span><span className={`shrink-0 text-sm font-semibold tabular-nums ${won ? "text-[#e4ba73]" : "text-slate-400"}`}>{team.score == null ? "—" : formatNumber(team.score, projected ? 1 : 0)}</span></div>;
        })}</div>
        {!projected && game.played && game.gameid && <p className="border-t border-white/5 px-3 py-1.5 text-[10px] text-[#e4ba73]/70">View box score →</p>}
    </>;
    const className = "block min-w-0 overflow-hidden rounded-xl border border-white/10 bg-[#0c111b] transition-colors";
    return !projected && game.played && game.gameid ? <Link to={`/games/${encodeURIComponent(game.gameid)}`} aria-label={`${game.teams.map((t) => t.team).join(" vs ")} box score`} className={`${className} hover:border-[#e4ba73]/60`}>{contents}</Link> : <div className={className}>{contents}</div>;
}
