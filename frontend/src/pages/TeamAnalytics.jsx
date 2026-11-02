import { Link, useParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { DataState, PageShell, SectionHeading, TeamMark } from "../components/ui";
import TeamSections from "../components/TeamSections";
import FourFactorRadar from "../components/analytics/FourFactorRadar";
import ProductionConcentration from "../components/analytics/ProductionConcentration";
import ResilienceMetrics from "../components/analytics/ResilienceMetrics";
import { formatDate } from "../lib/api";

export default function TeamAnalytics() {
    const { team } = useParams();
    const { data, loading, error } = useApi(`/teams/${encodeURIComponent(team)}/analytics`);
    return <PageShell><Link to={`/teams/${encodeURIComponent(team)}`} className="text-sm text-[#e4ba73]">← {team} overview</Link><DataState loading={loading} error={error}>{data && <>
        <div className="mt-7 flex flex-col items-start gap-4 sm:flex-row sm:items-center"><TeamMark name={team} src={data.profile.logo_url} size="h-16 w-16" /><div><p className="text-xs uppercase tracking-widest text-[#e4ba73]">{data.season} · {data.games} games</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-white">{team} analytics</h1><p className="mt-2 text-sm text-slate-400">Through {formatDate(data.as_of)}</p></div></div><TeamSections team={team} />
        {!data.games ? <div className="mt-10 rounded-xl border border-[#e4ba73]/20 bg-[#141c2a] p-7"><p className="text-xs uppercase tracking-wider text-[#e4ba73]">Preseason</p><h2 className="mt-3 text-xl font-semibold text-white">A new season, a new sample.</h2><p className="mt-3 max-w-xl text-sm leading-6 text-slate-400">Game analytics will populate after the first completed game. Explore returning production, departed leaders, and the roles incoming transfers held last season.</p><Link to={`/teams/${encodeURIComponent(team)}/transition`} className="mt-5 inline-block text-sm text-[#e4ba73]">Explore the season transition →</Link></div> : <>
            <section className="mt-10"><SectionHeading title="Four Factors" caption="Offensive strengths and defensive resistance, relative to the national field" /><FourFactorRadar data={data.four_factors} games={data.games} /></section>
            <section className="mt-10"><SectionHeading title="Who carries the production?" caption="Individual shares and the concentration of team output" /><ProductionConcentration data={data.concentration} />{data.player_games < data.games && <p className="mt-3 text-xs text-amber-200/70">Player box scores may not cover every completed team game; shares reflect the available player sample.</p>}</section>
            <section className="mt-10"><SectionHeading title="Resilience & consistency" caption="How results change in tight games, after losses, and away from home" /><ResilienceMetrics data={data.resilience} /></section>
            <details className="mt-10 border-t border-white/10 pt-5 text-xs leading-6 text-slate-500"><summary className="cursor-pointer text-slate-400">Methodology & sample</summary><p className="mt-3">All games and national comparisons use the selected season and date. Factors use ratios of aggregate totals: eFG% = (FGM + 0.5 × 3PM) / FGA; turnover % = TOV / (FGA + 0.475 × FTA + TOV); offensive rebound % = ORB / (ORB + opponent DRB); free-throw rate = FTM / FGA. Defense applies the same formulas to opponents. Percentiles use midranks for ties and require 3+ completed games. These measures are not adjusted for opponent strength.</p><a href="https://www.basketball-reference.com/about/factors.html" className="text-[#e4ba73] underline">Four Factors reference</a><span> · </span><a href="https://www.sports-reference.com/cbb/about/glossary.html" className="text-[#e4ba73] underline">College box-score formulas</a></details>
        </>}
    </>}</DataState></PageShell>;
}
