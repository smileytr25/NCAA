import { Link, useParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, GameSummary, Metric, PageShell, SectionHeading, TeamMark } from "../components/ui";
import TeamRoster from "../components/TeamRoster";
import TransitionSummary from "../components/transition/TransitionSummary";

function TeamDetail() {
    const { team } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}`);
    const profile = data?.team;
    const stats = data?.stats;
    const preseason = stats?.games === 0;
    const rankDetail = (key) => {
        const rank = data?.stat_ranks?.[key];
        return rank ? `#${rank.national} national · #${rank.conference} ${profile?.conference}` : "Rank available after 3 games";
    };

    return <PageShell>
        <Link to="/teams" className="text-sm text-[#e4ba73]">← All teams</Link>
        <DataState loading={loading} error={error}>
            {profile && <>
                <div className="mt-7 flex flex-wrap items-center gap-5 border-b border-white/10 pb-8"><TeamMark name={profile.team} src={profile.logo_url} size="h-20 w-20" /><div className="min-w-0 flex-1"><p className="text-xs font-semibold uppercase tracking-widest text-[#e4ba73]">{profile.conference}</p><h1 className="mt-2 text-4xl font-semibold tracking-tight text-white">{profile.team}</h1><p className="mt-2 text-sm text-slate-400">{stats?.wins ?? 0}–{stats?.losses ?? 0} · NET {profile.net_rank ? `#${profile.net_rank}` : "unranked"}{profile.ap_rank ? ` · AP #${profile.ap_rank}` : ""}</p></div><Link to={`/matchup?team=${encodeURIComponent(profile.team)}`} className="rounded-lg border border-white/20 px-4 py-2 text-sm text-white hover:border-[#e4ba73]">Compare team</Link></div>
                <nav aria-label="Team sections" className="mt-5 flex gap-5 border-b border-white/10 pb-3 text-sm"><span className="font-medium text-[#e4ba73]" aria-current="page">Overview</span><Link to={`/teams/${encodeURIComponent(team)}/transition`} className="text-slate-400 hover:text-white">Season transition →</Link></nav>
                {preseason ? <TransitionSummary team={team} /> : <section className="mt-9"><SectionHeading title="At a glance" caption="Per game · ranks among D-I teams with 3+ games" /><div className="grid grid-cols-2 gap-3 lg:grid-cols-4"><Metric label="Points" value={formatNumber(stats?.points)} detail={rankDetail("points")} /><Metric label="Allowed" value={formatNumber(stats?.points_allowed)} detail={rankDetail("points_allowed")} /><Metric label="Rebounds" value={formatNumber(stats?.rebounds)} detail={rankDetail("rebounds")} /><Metric label="Assists" value={formatNumber(stats?.assists)} detail={rankDetail("assists")} /><Metric label="Offensive rating" value={formatNumber(stats?.offensive_rating)} detail={rankDetail("offensive_rating")} /><Metric label="Defensive rating" value={formatNumber(stats?.defensive_rating)} detail={rankDetail("defensive_rating")} /><Metric label="Net rating" value={formatNumber(stats?.net_rating)} detail={rankDetail("net_rating")} /><Metric label="Games" value={stats?.games ?? 0} /></div></section>}
                <div className="mt-12 grid gap-10 lg:grid-cols-[1.2fr_0.8fr]"><section><SectionHeading title="Recent results" /><div className="grid gap-3 sm:grid-cols-2">{data.recent_games.map((game) => <GameSummary key={game.gameid} game={game} />)}</div>{!data.recent_games.length && <p className="text-sm text-slate-500">No completed games yet.</p>}</section><section><SectionHeading title="Upcoming" /><div className="overflow-hidden rounded-xl border border-white/10">{data.upcoming_games.map((game) => <div key={`${game.gameid}-${game.date}`} className="flex items-center gap-3 border-b border-white/10 bg-[#141c2a] px-4 py-3 text-sm last:border-0"><TeamMark name={game.opponent} src={game.opponent_logo} size="h-8 w-8" /><span className="min-w-0 flex-1 truncate">{game.location === "home" ? "vs" : "at"} {game.opponent_rank ? `#${game.opponent_rank} ` : ""}{game.opponent}</span><span className="shrink-0 text-xs text-slate-500">{formatDate(game.date)}</span></div>)}{!data.upcoming_games.length && <p className="p-5 text-sm text-slate-500">No future games listed.</p>}</div></section></div>
                <TeamRoster roster={data.roster} team={profile.team} />
            </>}
        </DataState>
    </PageShell>;
}

export default TeamDetail;
