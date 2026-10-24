import { Link, useParams } from "react-router-dom";
import { useApi } from "../lib/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, GameSummary, Metric, PageShell, PlayerPortrait, SectionHeading, TeamMark } from "../components/PlatformUI";

function TeamDetail() {
    const { team } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}`);
    const profile = data?.team;
    const stats = data?.stats;
    const rankDetail = (key) => {
        const rank = data?.stat_ranks?.[key];
        return rank ? `#${rank.national} national · #${rank.conference} ${profile?.conference}` : "Rank available after 3 games";
    };

    return <PageShell>
        <Link to="/teams" className="text-sm text-[#e4ba73]">← All teams</Link>
        <DataState loading={loading} error={error}>
            {profile && <>
                <div className="mt-7 flex flex-wrap items-center gap-5 border-b border-white/10 pb-8"><TeamMark name={profile.team} src={profile.logo_url} size="h-20 w-20" /><div className="min-w-0 flex-1"><p className="text-xs font-semibold uppercase tracking-widest text-[#e4ba73]">{profile.conference}</p><h1 className="mt-2 text-4xl font-semibold tracking-tight text-white">{profile.team}</h1><p className="mt-2 text-sm text-slate-400">{stats?.wins ?? 0}–{stats?.losses ?? 0} · NET {profile.net_rank ? `#${profile.net_rank}` : "unranked"}{profile.ap_rank ? ` · AP #${profile.ap_rank}` : ""}</p></div><Link to={`/matchup?team=${encodeURIComponent(profile.team)}`} className="rounded-lg border border-white/20 px-4 py-2 text-sm text-white hover:border-[#e4ba73]">Compare team</Link></div>
                <section className="mt-9"><SectionHeading title="At a glance" caption="Per game, latest stored season · ranks among D-I teams with 3+ games" /><div className="grid grid-cols-2 gap-3 lg:grid-cols-4"><Metric label="Points" value={formatNumber(stats?.points)} detail={rankDetail("points")} /><Metric label="Allowed" value={formatNumber(stats?.points_allowed)} detail={rankDetail("points_allowed")} /><Metric label="Rebounds" value={formatNumber(stats?.rebounds)} detail={rankDetail("rebounds")} /><Metric label="Assists" value={formatNumber(stats?.assists)} detail={rankDetail("assists")} /><Metric label="Offensive rating" value={formatNumber(stats?.offensive_rating)} detail={rankDetail("offensive_rating")} /><Metric label="Defensive rating" value={formatNumber(stats?.defensive_rating)} detail={rankDetail("defensive_rating")} /><Metric label="Net rating" value={formatNumber(stats?.net_rating)} detail={rankDetail("net_rating")} /><Metric label="Games" value={stats?.games ?? 0} /></div></section>
                <div className="mt-12 grid gap-10 lg:grid-cols-[1.2fr_0.8fr]"><section><SectionHeading title="Recent results" /><div className="grid gap-3 sm:grid-cols-2">{data.recent_games.map((game) => <GameSummary key={game.gameid} game={game} />)}</div>{!data.recent_games.length && <p className="text-sm text-slate-500">No completed games yet.</p>}</section><section><SectionHeading title="Upcoming" /><div className="overflow-hidden rounded-xl border border-white/10">{data.upcoming_games.map((game) => <div key={`${game.gameid}-${game.date}`} className="flex items-center gap-3 border-b border-white/10 bg-[#141c2a] px-4 py-3 text-sm last:border-0"><TeamMark name={game.opponent} src={game.opponent_logo} size="h-8 w-8" /><span className="min-w-0 flex-1 truncate">{game.location === "home" ? "vs" : "at"} {game.opponent_rank ? `#${game.opponent_rank} ` : ""}{game.opponent}</span><span className="shrink-0 text-xs text-slate-500">{formatDate(game.date)}</span></div>)}{!data.upcoming_games.length && <p className="p-5 text-sm text-slate-500">No future games listed.</p>}</div></section></div>
                <section className="mt-12"><SectionHeading title="Roster production" caption="Per game averages · scoring order within team" /><div className="overflow-x-auto rounded-xl border border-white/10"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-white/5 text-xs uppercase tracking-wider text-slate-500"><tr><th className="px-4 py-3">Player</th><th className="px-4 py-3 text-right">GP</th><th className="px-4 py-3 text-right">PTS</th><th className="px-4 py-3 text-right">REB</th><th className="px-4 py-3 text-right">AST</th></tr></thead><tbody>{data.roster.map((row) => <tr key={row.player} className="border-t border-white/5"><td className="px-4 py-3"><Link to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(profile.team)}`} className="flex items-center gap-3 font-medium text-white hover:text-[#e4ba73]"><PlayerPortrait name={row.player} src={row.photo_url} size="h-8 w-8" /><span><span className="block">{row.player}</span><span className="text-[11px] font-normal text-slate-500">#{row.scoring_rank} team scoring</span></span></Link></td><td className="px-4 py-3 text-right text-slate-400">{row.gp}</td><td className="px-4 py-3 text-right tabular-nums">{formatNumber(row.pts)}</td><td className="px-4 py-3 text-right tabular-nums">{formatNumber(row.trb)}</td><td className="px-4 py-3 text-right tabular-nums">{formatNumber(row.ast)}</td></tr>)}</tbody></table>{!data.roster.length && <p className="p-5 text-sm text-slate-500">No player data yet.</p>}</div></section>
            </>}
        </DataState>
    </PageShell>;
}

export default TeamDetail;
