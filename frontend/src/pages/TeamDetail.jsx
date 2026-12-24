import FormChart from "../components/FormChart";
import { Link, useParams } from "react-router-dom";
import { ArrowLeftRight } from "lucide-react";
import WatchOptions from "../components/WatchOptions";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { BackLink, DataState, GameSummary, Metric, PageShell, SectionHeading, SkeletonRows, StatGrid, TeamMark } from "../components/ui";
import EntityHeader from "../components/ui/EntityHeader";
import TeamRoster from "../components/TeamRoster";
import TransitionSummary from "../components/transition/TransitionSummary";
import TeamSections from "../components/TeamSections";

function TeamDetail() {
    const { team } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}`);
    const profile = data?.team;
    const stats = data?.stats;
    const record = data?.record;
    const preseason = stats?.games === 0;
    const rankDetail = (key) => {
        const rank = data?.stat_ranks?.[key];
        return rank ? `#${rank.national} nationally · #${rank.conference} in ${profile?.conference}` : "Rank after 3 games";
    };

    return <PageShell>
        <BackLink to="/teams">Teams</BackLink>
        <DataState loading={loading} error={error} skeleton={<div className="mt-6"><SkeletonRows rows={6} /></div>}>
            {profile && <>
                <EntityHeader
                    media={<TeamMark name={profile.team} src={profile.logo_url} size="h-16 w-16 sm:h-20 sm:w-20" />}
                    eyebrow={profile.conference}
                    title={profile.team}
                    meta={<><span className="font-semibold tabular-nums text-slate-200">{record?.wins ?? stats?.wins ?? 0}–{record?.losses ?? stats?.losses ?? 0}</span>{record && <span>Sports Reference and ESPN finals through {formatDate(record.as_of)}</span>}{profile.net_rank && <span className="tabular-nums">NET #{profile.net_rank}</span>}{profile.ap_rank && <span className="badge badge-accent">AP #{profile.ap_rank}</span>}</>}
                    action={<Link to={`/matchup?team=${encodeURIComponent(profile.team)}`} className="btn btn-secondary"><ArrowLeftRight aria-hidden="true" size={16} strokeWidth={2} />Compare</Link>}
                />
                <TeamSections team={team} />
                {preseason ? <TransitionSummary team={team} /> : <section>
                    <SectionHeading title="At a glance" caption="Per game · ranks among D-I teams with 3+ games" />
                    <StatGrid>
                        <Metric label="Points" value={formatNumber(stats?.points)} detail={rankDetail("points")} />
                        <Metric label="Allowed" value={formatNumber(stats?.points_allowed)} detail={rankDetail("points_allowed")} />
                        <Metric label="Rebounds" value={formatNumber(stats?.rebounds)} detail={rankDetail("rebounds")} />
                        <Metric label="Assists" value={formatNumber(stats?.assists)} detail={rankDetail("assists")} />
                        <Metric label="Offensive rating" value={formatNumber(stats?.offensive_rating)} detail={rankDetail("offensive_rating")} />
                        <Metric label="Defensive rating" value={formatNumber(stats?.defensive_rating)} detail={rankDetail("defensive_rating")} />
                        <Metric label="Net rating" value={formatNumber(stats?.net_rating)} detail={rankDetail("net_rating")} />
                        <Metric label="Box-score games" value={stats?.games ?? 0} />
                    </StatGrid>
                    <FormChart games={data.recent_games} team={profile.team}/>
                </section>}
                <div className="mt-14 grid gap-12 lg:grid-cols-[minmax(0,1fr)_22rem] lg:gap-10">
                    <section className="min-w-0">
                        <SectionHeading title="Recent results" caption="Stored box scores" />
                        {data.recent_games.length ? <div className="stagger grid gap-3 md:grid-cols-2">{data.recent_games.map((game) => <GameSummary key={game.gameid} game={game} />)}</div> : <p className="text-sm text-slate-500">No completed games yet.</p>}
                    </section>
                    <section className="min-w-0">
                        <SectionHeading title="Upcoming" />
                        <div className="card list overflow-hidden">
                            {data.upcoming_games.map((game) => <div key={`${game.gameid}-${game.date}`} className="list-row flex-col items-stretch gap-2 py-3">
                                <div className="flex items-center gap-3">
                                    <TeamMark name={game.opponent} src={game.opponent_logo} size="h-7 w-7" />
                                    <span className="min-w-0 flex-1 truncate text-[14px]"><span className="text-slate-500">{game.location === "home" ? "vs" : "at"}</span> {game.opponent_rank ? <span className="text-[12px] font-semibold text-slate-500">{game.opponent_rank} </span> : ""}<span className="font-semibold text-slate-100">{game.opponent}</span></span>
                                    <span className="shrink-0 text-[13px] tabular-nums text-slate-500">{formatDate(game.date)}</span>
                                </div>
                                <WatchOptions game={game} compact />
                            </div>)}
                            {!data.upcoming_games.length && <p className="p-5 text-sm text-slate-500">No future games listed.</p>}
                        </div>
                    </section>
                </div>
                <TeamRoster roster={data.roster} team={profile.team} />
            </>}
        </DataState>
    </PageShell>;
}

export default TeamDetail;
