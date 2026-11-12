import { Link } from "react-router-dom";
import { PlayerPortrait, SectionHeading, TeamMark } from "./ui";

const hasRank = (rank) => rank !== null && rank !== undefined && rank !== "" && rank !== "NR" && Number.isFinite(Number(rank));

function TeamLine({ name, logo, rank, score, dim }) {
    return <div className="flex items-center gap-2.5">
        <TeamMark name={name} src={logo} size="h-6 w-6" />
        {hasRank(rank) && <span className="text-[12px] font-semibold tabular-nums text-slate-500">{rank}</span>}
        <span className={`min-w-0 flex-1 truncate text-[14px] ${dim ? "text-slate-400" : "font-semibold text-slate-100"}`}>{name}</span>
        <span className={`text-[15px] font-semibold tabular-nums ${dim ? "text-slate-500" : "text-slate-100"}`}>{score}</span>
    </div>;
}

function GameHighlight({ title, game, value }) {
    if (!game) return null;
    const awayWon = Number(game.away_points) > Number(game.home_points);
    const content = <>
        <div className="flex items-baseline justify-between gap-3"><p className="text-[13px] font-medium text-slate-400">{title}</p><p className="text-[13px] font-semibold tabular-nums text-accent">{value}</p></div>
        <div className="mt-3.5 space-y-2">
            <TeamLine name={game.away_team} logo={game.away_logo} rank={game.away_rank} score={game.away_points} dim={!awayWon} />
            <TeamLine name={game.home_team} logo={game.home_logo} rank={game.home_rank} score={game.home_points} dim={awayWon} />
        </div>
    </>;
    return game.gameid && game.box_score_available !== false
        ? <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="card card-interactive block p-4">{content}</Link>
        : <article className="card p-4">{content}</article>;
}

const LEADERS = [["Points", "pts"], ["Rebounds", "trb"], ["Assists", "ast"], ["Three-pointers", "fg3m"], ["Steals", "stl"], ["Blocks", "blk"]];

function AnalyticStandouts({ games, boxScores }) {
    if (!games.length || !boxScores.length) return null;
    const margin = (game) => Math.abs(game.away_points - game.home_points);
    const biggest = games.reduce((best, game) => margin(game) > margin(best) ? game : best, games[0]);
    const closest = games.reduce((best, game) => margin(game) < margin(best) ? game : best, games[0]);
    const rankValue = (rank) => {
        if (rank === null || rank === undefined || rank === "" || rank === "NR") return 100;
        const value = Number(rank);
        return Number.isFinite(value) ? value : 100;
    };
    const marquee = games.reduce((best, game) => rankValue(game.away_rank) + rankValue(game.home_rank) < rankValue(best.away_rank) + rankValue(best.home_rank) ? game : best, games[0]);
    const leaders = LEADERS.map(([label, key]) => [label, key, boxScores.reduce((best, row) => Number(row[key]) > Number(best[key]) ? row : best, boxScores[0])]);

    return <section className="mt-16">
        <SectionHeading title="Standouts" caption="The games and performances that defined the day" />
        <div className="stagger grid gap-3 md:grid-cols-3">
            <GameHighlight title="Biggest margin" game={biggest} value={`+${margin(biggest)}`} />
            <GameHighlight title="Closest finish" game={closest} value={margin(closest) === 0 ? "Tied" : `${margin(closest)} pt${margin(closest) === 1 ? "" : "s"}`} />
            <GameHighlight title="Marquee matchup" game={marquee} value={hasRank(marquee.away_rank) || hasRank(marquee.home_rank) ? "Ranked" : "Top pairing"} />
        </div>
        <h3 className="mb-3 mt-8 text-[15px] font-semibold text-slate-100">Individual leaders</h3>
        <div className="stat-grid sm:grid-cols-2 lg:grid-cols-3">
            {leaders.map(([label, key, player]) => <Link key={key} to={`/players/${encodeURIComponent(player.player)}?team=${encodeURIComponent(player.team || "")}`} className="flex items-center gap-3 px-4 py-3.5 transition-colors hover:!bg-raised">
                <PlayerPortrait name={player.player} src={player.playerLogo} size="h-10 w-10" />
                <div className="min-w-0 flex-1">
                    <p className="text-[12px] text-slate-500">{label}</p>
                    <p className="truncate text-[14px] font-semibold text-slate-100">{player.player}</p>
                    <p className="truncate text-[12px] text-slate-500">{player.team}</p>
                </div>
                <p className="text-2xl font-semibold tabular-nums tracking-[-0.02em] text-slate-100">{player[key]}</p>
            </Link>)}
        </div>
    </section>;
}

export default AnalyticStandouts;
