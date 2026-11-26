import { Link } from "react-router-dom";
import { TeamMark } from "../ui";
import { formatDate, formatNumber } from "../../lib/api";

// Whole-number chances that add up to 100: the favorite's is rounded and the underdog gets the rest
// (50.5% and 49.5% would otherwise both round up and show 51% and 50%).
function chances(teams) {
    const p = teams.map((team) => team.win_prob);
    if (p.length !== 2 || p.some((value) => value == null)) return p.map((value) => (value == null ? null : Math.round(value * 100)));
    const favorite = p[0] >= p[1] ? 0 : 1;
    const shown = [0, 0];
    shown[favorite] = Math.round(p[favorite] * 100);
    shown[1 - favorite] = 100 - shown[favorite];
    return shown;
}

export default function BracketMatchup({ game, projected = false }) {
    const linked = !projected && game.played && game.gameid;
    const shown = chances(game.teams);
    const contents = <>
        <div className="flex justify-between gap-3 px-3 pb-1 pt-2 text-[11px] font-medium text-slate-500"><span className={projected && game.upset ? "text-accent" : ""}>{projected ? (game.upset ? "Upset pick" : "Projection") : game.played ? "Final" : "Upcoming"}</span><span className="tabular-nums">{projected ? (game.advance_probability != null && game.round > 1 ? `${Math.round(game.advance_probability * 100)}% to get here and win` : "Chance to win") : game.date ? formatDate(game.date) : "Neutral site"}</span></div>
        <div className="pb-1">{game.teams.map((team, i) => {
            const won = game.winner?.team === team.team;
            const decided = Boolean(game.winner);
            return <div key={`${team.team}-${i}`} className="flex h-9 items-center gap-2 px-3">
                <span className="w-4 shrink-0 text-right text-[11px] font-semibold tabular-nums text-slate-500">{team.seed ?? "—"}</span>
                <TeamMark name={team.team} src={team.logo_url} size="h-5 w-5" />
                <span className={`min-w-0 flex-1 truncate text-[13px] ${won ? "font-semibold text-slate-100" : decided ? "text-slate-500" : "text-slate-300"}`} title={team.team}>{team.team}</span>
                <span className={`shrink-0 text-[13px] font-semibold tabular-nums ${won ? "text-slate-100" : "text-slate-500"}`}>{projected ? (shown[i] == null ? "—" : `${shown[i]}%`) : team.score == null ? "—" : formatNumber(team.score, 0)}</span>
            </div>;
        })}</div>
    </>;
    const history = projected && game.preseason_points ? ` · preseason poll ${game.preseason_points > 0 ? "+" : ""}${game.preseason_points.toFixed(1)} pts for ${game.winner.team}` : "";
    const odds = projected && game.teams.every((team) => team.win_prob != null) ? game.teams.map((team, i) => `${team.team} ${shown[i]}%`).join(" · ") + history : undefined;
    const className = "card card-raised block min-w-0";
    return linked
        ? <Link to={`/games/${encodeURIComponent(game.gameid)}`} aria-label={`${game.teams.map((t) => t.team).join(" vs ")} box score`} className={`${className} card-interactive hover:!bg-surface-hover`}>{contents}</Link>
        : <div className={className} title={odds}>{contents}</div>;
}
