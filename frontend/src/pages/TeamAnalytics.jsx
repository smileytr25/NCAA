import { Link, useParams } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { BackLink, DataState, Disclosure, EmptyState, PageShell, SectionHeading, SkeletonRows, TeamMark } from "../components/ui";
import EntityHeader from "../components/ui/EntityHeader";
import TeamSections from "../components/TeamSections";
import FourFactorRadar from "../components/analytics/FourFactorRadar";
import ProductionConcentration from "../components/analytics/ProductionConcentration";
import ResilienceMetrics from "../components/analytics/ResilienceMetrics";
import { formatDate } from "../lib/api";

export default function TeamAnalytics() {
    const { team } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}/analytics`);
    return <PageShell>
        <BackLink to={`/teams/${encodeURIComponent(team)}`}>{team}</BackLink>
        <DataState loading={loading} error={error} skeleton={<div className="mt-6"><SkeletonRows rows={6} /></div>}>{data && <>
            <EntityHeader media={<TeamMark name={team} src={data.profile.logo_url} size="h-16 w-16 sm:h-20 sm:w-20" />} eyebrow={`${data.season} · ${data.games} games`} title={team} meta={<span>Advanced analytics through {formatDate(data.as_of)}</span>} />
            <TeamSections team={team} />
            {!data.games ? <EmptyState title="A new season, a new sample" action={<Link to={`/teams/${encodeURIComponent(team)}/transition`} className="btn btn-secondary">Explore the season transition<ChevronRight aria-hidden="true" size={16} strokeWidth={2} /></Link>}>Game analytics fill in after the first completed game. Meanwhile, see returning production, departed leaders, and the roles incoming transfers held last season.</EmptyState> : <>
                <section><SectionHeading title="Four Factors" caption="Offensive strengths and defensive resistance against the national field" /><FourFactorRadar data={data.four_factors} games={data.games} /></section>
                <section className="mt-14"><SectionHeading title="Who carries the production?" caption="Individual shares and how concentrated the team’s output is" /><ProductionConcentration data={data.concentration} />{data.player_games < data.games && <p className="mt-3 text-[13px] text-caution/80">Player box scores may not cover every completed team game; shares reflect the available player sample.</p>}</section>
                <section className="mt-14"><SectionHeading title="Resilience and consistency" caption="How results change in tight games, after losses, and away from home" /><ResilienceMetrics data={data.resilience} /></section>
                <Disclosure summary="Methodology and sample" className="mt-14 border-t border-line pt-6">
                    <p>All games and national comparisons use the selected season and date. Factors use ratios of aggregate totals: eFG% = (FGM + 0.5 × 3PM) / FGA; turnover % = TOV / (FGA + 0.475 × FTA + TOV); offensive rebound % = ORB / (ORB + opponent DRB); free-throw rate = FTM / FGA. Defense applies the same formulas to opponents. Percentiles use midranks for ties and require 3+ completed games. These measures are not adjusted for opponent strength.</p>
                    <p className="flex flex-wrap gap-4"><a href="https://www.basketball-reference.com/about/factors.html" className="link">Four Factors reference</a><a href="https://www.sports-reference.com/cbb/about/glossary.html" className="link">College box-score formulas</a></p>
                </Disclosure>
            </>}
        </>}</DataState>
    </PageShell>;
}
