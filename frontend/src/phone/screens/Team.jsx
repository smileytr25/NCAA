/** A team on the phone: its color, record, per-game numbers with national ranks, schedule, and roster. */
import { useParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { TeamColor } from "../../context/TeamColorsContext";
import { formatNumber } from "../../lib/formatters";
import { PlayerPortrait } from "../../components/ui";
import { Empty, GameList, Logo, OpenOnTv, Section, Skeleton, TopBar } from "../ui";

const STATS = [["points", "Points"], ["points_allowed", "Allowed"], ["offensive_rating", "Offense"], ["defensive_rating", "Defense"], ["net_rating", "Net rating"], ["rebounds", "Rebounds"]];

/** The team page's upcoming games carry only the opponent's logo; fill in both sides. */
function withLogos(game, team) {
    const home = game.home_team === team.team;
    return { ...game, away_logo: game.away_logo || (home ? game.opponent_logo : team.logo_url), home_logo: game.home_logo || (home ? team.logo_url : game.opponent_logo) };
}

export default function Team() {
    const { team: name } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(name)}`);
    if (loading && !data) return <><TopBar /><Skeleton height={180} /><Skeleton height={300} className="mt-4" /></>;
    if (error || !data?.team) return <><TopBar /><Empty title="Couldn’t load this team">{error}</Empty></>;
    const { team, stats, stat_ranks: ranks } = data;
    const roster = [...(data.roster || [])].sort((a, b) => (b.pts ?? 0) - (a.pts ?? 0));
    return <TeamColor team={team.team} className="block">
        <TopBar />
        <section className="ph-hero flex items-center gap-4" style={{ "--viz-home": "#141417" }}>
            <Logo name={team.team} src={team.logo_url} size={76} plate />
            <div className="min-w-0">
                <p className="text-[11.5px] font-bold uppercase tracking-[0.08em] opacity-80">{team.conference}</p>
                <h1 className="text-[28px] font-bold leading-tight tracking-[-0.03em]">{team.team}</h1>
                <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px] text-[var(--ph-muted)]">
                    <span className="text-[17px] font-bold ph-num text-[var(--ph-text)]">{stats?.wins ?? 0}–{stats?.losses ?? 0}</span>
                    {team.ap_rank && <span className="rounded-full bg-white px-2.5 py-0.5 text-[12px] font-bold text-[#0b0b0d]">AP #{team.ap_rank}</span>}
                    {team.net_rank && <span className="ph-num">NET #{team.net_rank}</span>}
                </p>
            </div>
        </section>
        <div className="mt-3 flex justify-center empty:hidden"><OpenOnTv path={`/teams/${encodeURIComponent(team.team)}`} /></div>
        {stats?.games > 0 && <Section title="Per game" caption="Rank in D-I">
            <div className="grid grid-cols-3 gap-2">{STATS.map(([key, label]) => <div key={key} className="ph-card px-3 py-3">
                <p className="text-[11.5px] font-semibold text-[var(--ph-dim)]">{label}</p>
                <p className="mt-0.5 text-[21px] font-bold ph-num tracking-[-0.02em]">{formatNumber(stats[key], 1)}</p>
                <p className="text-[11.5px] ph-num text-[var(--ph-muted)]">{ranks?.[key] ? `#${ranks[key].national}` : "—"}</p>
            </div>)}</div>
        </Section>}
        {data.upcoming_games?.length > 0 && <Section title="Coming up"><GameList games={data.upcoming_games.slice(0, 5).map((game) => withLogos(game, team))} /></Section>}
        {data.recent_games?.length > 0 && <Section title="Recent results"><GameList games={data.recent_games} /></Section>}
        {roster.length > 0 && <Section title="Roster" caption="Per game">
            <ul className="ph-list">{roster.map((player) => <li key={player.player_id || player.player} className="ph-row">
                <PlayerPortrait name={player.player} src={player.photo_url} size="h-11 w-11" />
                <span className="min-w-0 flex-1"><span className="block truncate text-[15.5px] font-semibold">{player.player}</span><span className="block truncate text-[12px] text-[var(--ph-dim)]">{[player.jersey_number && `#${player.jersey_number}`, player.class_year, player.height].filter(Boolean).join(" · ")}</span></span>
                <span className="text-right text-[12.5px] ph-num text-[var(--ph-muted)]"><b className="text-[15px] text-[var(--ph-text)]">{formatNumber(player.pts, 1)}</b> pts<br />{formatNumber(player.trb, 1)} reb · {formatNumber(player.ast, 1)} ast</span>
            </li>)}</ul>
        </Section>}
    </TeamColor>;
}
