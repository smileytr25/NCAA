/** A team on the TV: a hero in its color, its numbers with national ranks, its next and latest games, and its roster. */
import { useParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { TeamColor } from "../../context/TeamColorsContext";
import { formatNumber } from "../../lib/formatters";
import { PlayerPortrait } from "../../components/ui";
import { GameTile, Logo, Message, Row, Skeleton } from "../ui";

const STATS = [
    ["points", "Points", 1], ["points_allowed", "Allowed", 1], ["offensive_rating", "Offense", 1],
    ["defensive_rating", "Defense", 1], ["net_rating", "Net rating", 1], ["rebounds", "Rebounds", 1], ["assists", "Assists", 1],
];

/**
 * The team page's upcoming games carry only the opponent's logo; fill in both sides for a game tile. (Their
 * ``team_rank`` / ``opponent_rank`` aren't AP ranks, so the tile leaves ranks off rather than mix systems.)
 */
function withLogos(game, team) {
    const home = game.home_team === team.team;
    return {
        ...game,
        away_logo: game.away_logo || (home ? game.opponent_logo : team.logo_url),
        home_logo: game.home_logo || (home ? team.logo_url : game.opponent_logo),
    };
}

export default function Team() {
    const { team: name } = useParams();
    const { data, loading, error, refresh } = useApi(`/teams/${encodeURIComponent(name)}`);
    if (loading && !data) return <><Skeleton height={190} /><Skeleton height={110} className="mt-6" /></>;
    if (!data?.team) return <Message title="Couldn’t load this team" onRetry={refresh}>{error || "It may have moved."}</Message>;
    const { team, stats, stat_ranks: ranks } = data;
    const record = data.record || stats;
    const upcoming = (data.upcoming_games || []).map((game) => withLogos(game, team));
    const recent = data.recent_games || [];
    const roster = [...(data.roster || [])].sort((a, b) => (b.pts ?? 0) - (a.pts ?? 0));
    return <TeamColor team={team.team} className="block">
        <section className="tv-hero court-matchup flex items-center gap-8 px-10 py-8" style={{ "--viz-home": "var(--color-surface)" }}>
            <Logo name={team.team} src={team.logo_url} size={112} plate />
            <div className="min-w-0">
                <p className="tv-eyebrow !text-[var(--tv-text)] opacity-80">{team.conference}</p>
                <h1 className="court-display mt-1 text-[62px] uppercase">{team.team}</h1>
                <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[16px] text-[var(--tv-muted)]">
                    <span className="court-display text-[30px] text-[var(--tv-text)]">{record?.wins ?? 0}–{record?.losses ?? 0}</span>
                    {team.ap_rank && <span className="rounded-full bg-white px-3 py-0.5 text-[13px] font-bold text-[var(--color-canvas)]">AP #{team.ap_rank}</span>}
                    {team.net_rank && <span className="tv-num">NET #{team.net_rank}</span>}
                </p>
            </div>
        </section>

        {stats?.games > 0 && <section className="tv-row">
            <div className="tv-row-head"><h2 className="tv-heading court-slash">Per game</h2><span className="tv-caption">National rank among teams with 3+ games</span></div>
            <div className="tv-row-scroller" data-row-scroll>{STATS.map(([key, label, digits]) => <div key={key} tabIndex={0} data-focus-key={`stat:${key}`} className="tv-card tv-focusable flex w-[150px] flex-none flex-col px-4 py-3.5">
                <span className="text-[12.5px] font-semibold text-[var(--tv-dim)]">{label}</span>
                <span className="court-display mt-1.5 text-[38px]">{formatNumber(stats[key], digits)}</span>
                <span className="text-[12.5px] tv-num text-[var(--tv-muted)]">{ranks?.[key] ? `#${ranks[key].national} in D-I` : "—"}</span>
            </div>)}</div>
        </section>}

        {upcoming.length > 0 && <Row title="Coming up">{upcoming.map((game) => <GameTile key={`${game.gameid}-${game.date}`} game={game} />)}</Row>}
        {recent.length > 0 && <Row title="Recent results">{recent.map((game) => <GameTile key={game.gameid} game={game} />)}</Row>}

        {roster.length > 0 && <section className="tv-row">
            <div className="tv-row-head"><h2 className="tv-heading court-slash">Roster</h2><span className="tv-caption">Per game, top scorers first</span></div>
            <div className="tv-row-scroller" data-row-scroll>{roster.map((player) => <div key={player.player_id || player.player} tabIndex={0} data-focus-key={`player:${player.player}`}
                className="tv-card tv-focusable flex w-[250px] flex-none items-center gap-3 px-4 py-3.5">
                <PlayerPortrait name={player.player} src={player.photo_url} size="h-14 w-14" />
                <div className="min-w-0">
                    <p className="truncate text-[15px] font-semibold">{player.player}</p>
                    <p className="truncate text-[12px] text-[var(--tv-dim)]">{[player.jersey_number && `#${player.jersey_number}`, player.class_year, player.height].filter(Boolean).join(" · ")}</p>
                    <p className="mt-1 text-[13px] tv-num text-[var(--tv-muted)]"><b className="text-[var(--tv-text)]">{formatNumber(player.pts, 1)}</b> pts · {formatNumber(player.trb, 1)} reb · {formatNumber(player.ast, 1)} ast</p>
                </div>
            </div>)}</div>
        </section>}
    </TeamColor>;
}
