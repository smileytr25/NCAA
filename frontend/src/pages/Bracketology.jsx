import { useState } from "react";
import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import TeamsToWatch from "../components/bracket/TeamsToWatch";
import TournamentBracket from "../components/bracket/TournamentBracket";
import { DataState, Disclosure, EmptyState, Metric, PageHeading, PageShell, SectionHeading, Segmented, SkeletonRows, StatGrid, Tabs, TeamMark } from "../components/ui";
import { formatDate } from "../lib/api";
import { useApi } from "../hooks/useApi";

function BidList({ title, caption, teams, opening }) {
    return <section className="mt-10 first:mt-0">
        <SectionHeading title={<span>{title} <span className="ml-1 font-medium tabular-nums text-slate-500">{teams.length}</span></span>} caption={caption} />
        <div className="stat-grid stagger md:grid-cols-2 xl:grid-cols-3">{teams.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="flex min-w-0 items-center gap-3 px-4 py-3 transition-colors hover:!bg-raised">
            <span className="w-5 shrink-0 text-right text-[13px] font-semibold tabular-nums text-slate-500">{team.seed}</span>
            <TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" />
            <span className="min-w-0 flex-1"><span className="block truncate text-[14px] font-medium text-slate-100">{team.team}</span><span className="block truncate text-[12px] text-slate-500">{team.conference}{team.kenpom_rank ? ` · KenPom ${team.kenpom_rank}` : ""}{team.ap_rank ? ` · AP ${team.ap_rank}` : ""}</span></span>
            {team.bid_source === "recorded" && <span className="badge badge-positive">Champion</span>}
            {team.true_seed != null && team.true_seed !== team.seed && <span className="badge badge-caution" title={`True seed ${team.true_seed}; moved to satisfy the bracketing rules`}>Moved {team.seed > team.true_seed ? "down" : "up"}</span>}
            {opening.has(team.team) && <span className="badge">Opening Round</span>}
        </Link>)}</div>
    </section>;
}

const ROUND_NAMES = { 0: "Opening round", 1: "First round", 2: "Second round", 3: "Sweet 16", 4: "Elite Eight", 5: "Final Four", 6: "Championship" };
const pct = (value) => value == null ? "—" : value >= 0.995 ? "99%+" : value < 0.005 ? "<1%" : `${Math.round(value * 100)}%`;

function TitleOdds({ odds }) {
    const top = odds.slice(0, 12);
    const best = top[0]?.champion || 1;
    return <section className="mt-14">
        <SectionHeading title="Who wins it all" caption="Odds from 2,000 simulated tournaments. The bracket above is one path through them." />
        <div className="card list overflow-hidden">
            <div className="grid grid-cols-[1.25rem_minmax(0,1fr)_3.5rem_3.5rem] items-center gap-3 px-4 py-2.5 text-[12px] font-medium text-slate-500 sm:grid-cols-[1.25rem_minmax(0,1fr)_7rem_3.5rem_3.5rem]"><span /><span>Team</span><span className="hidden sm:block" /><span className="text-right">Final Four</span><span className="text-right">Title</span></div>
            {top.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="list-row grid grid-cols-[1.25rem_minmax(0,1fr)_3.5rem_3.5rem] gap-3 sm:grid-cols-[1.25rem_minmax(0,1fr)_7rem_3.5rem_3.5rem]">
                <span className="text-right text-[13px] font-semibold tabular-nums text-slate-500">{team.seed}</span>
                <span className="flex min-w-0 items-center gap-3"><TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" /><span className="truncate text-[14px] font-medium text-slate-100">{team.team}</span></span>
                <span aria-hidden="true" className="meter hidden sm:block"><span style={{ width: `${Math.max(3, (team.champion / best) * 100)}%` }} /></span>
                <span className="text-right text-[14px] tabular-nums text-slate-300">{pct(team.final_four)}</span>
                <span className="text-right text-[14px] font-semibold tabular-nums text-slate-100">{pct(team.champion)}</span>
            </Link>)}
        </div>
    </section>;
}

function ProjectionNotes({ bracket }) {
    const placement = bracket.placement;
    const upsets = bracket.uncertainty;
    return <>
        <p>{bracket.method}</p>
        <p>{bracket.model_note}</p>
        <p>{bracket.auto_count} automatic bids · {bracket.at_large_count} at-large bids · {bracket.proxy_count} conferences still showing a projected leader instead of a recorded champion.</p>
        {placement && <p>Regional balance: {Object.entries(placement.region_totals).map(([name, total]) => `${name} ${total}`).join(" · ")} (the committee aims for no more than six points between regions; this spread is {placement.balance_spread}).{" "}
            {placement.moved.length ? `Teams moved off their true seed line to satisfy the bracketing rules: ${placement.moved.map((move) => `${move.team} (${move.true_seed} → ${move.seed})`).join(", ")}.` : "No team moved off its true seed line."}
            {placement.head_to_head_calls?.length ? ` Head-to-head results decided the bubble order for ${placement.head_to_head_calls.join(", ")}.` : ""}
            {placement.unresolved_conflicts ? ` ${placement.unresolved_conflicts} bracketing conflicts could not be resolved.` : ""}</p>}
        {upsets && <>
            <p>Each game’s margin blends this site’s opponent-adjusted model with KenPom’s (KenPom carries more of it until teams have played more games) and becomes a win probability on a curve fit to every NCAA tournament game from {upsets.calibration_years[0]} to {upsets.calibration_years[1]} ({upsets.calibration_games.toLocaleString()} games, a {upsets.margin_sd_equivalent}-point single-game spread). The title odds above come from {upsets.trials.toLocaleString()} simulated tournaments.</p>
            <p>Upsets in the projected bracket follow a threshold for each seed pairing. The better seed is picked unless the underdog’s chance reaches the number below, which is set so that brackets built this way have as many upsets in each round, and for each pairing, as real tournaments have had. Each round stays within the typical range of upsets seen since 2008, no pairing sweeps, and double-digit seeds can’t crowd the Elite Eight. The Final Four and title game follow the model.</p>
            {upsets.first_round_thresholds?.length > 0 && <div className="table-wrap"><table className="data-table data-table-compact min-w-[420px]"><thead><tr><th>First-round pairing</th><th className="num">Historical upset rate</th><th className="num">Underdog needs</th></tr></thead>
                <tbody>{upsets.first_round_thresholds.map((row) => <tr key={row.pairing}><td className="text-slate-300">{row.pairing.replace("-", " vs ")}</td><td className="num">{Math.round((row.raw_rate ?? row.rate) * 100)}% <span className="muted">({row.upsets} of {row.games})</span></td><td className="num strong">{Math.round(row.threshold * 100)}% to win</td></tr>)}</tbody></table></div>}
            {upsets.second_round_thresholds?.length > 0 && <div className="table-wrap"><table className="data-table data-table-compact min-w-[420px]"><thead><tr><th>Second-round pairing</th><th className="num">Historical upset rate</th><th className="num">Underdog needs</th></tr></thead>
                <tbody>{upsets.second_round_thresholds.map((row) => <tr key={row.pairing}><td className="text-slate-300">{row.pairing.replace("-", " vs ")}</td><td className="num">{Math.round(row.rate * 100)}%</td><td className="num strong">{row.threshold != null ? `${Math.round(row.threshold * 100)}% to win` : "—"}</td></tr>)}</tbody></table></div>}
            <div className="table-wrap"><table className="data-table data-table-compact min-w-[420px]"><thead><tr><th>Round</th><th className="num">Games</th><th className="num">Upsets in this bracket</th><th className="num">Per tournament, 2008–25</th></tr></thead>
                <tbody>{upsets.rounds.filter((round) => round.round > 0 && round.round < 5).map((round) => <tr key={round.round}><td className="text-slate-300">{ROUND_NAMES[round.round]}</td><td className="num">{round.games}</td><td className="num strong">{round.upsets_picked}</td><td className="num">{round.historical_average != null ? round.historical_average.toFixed(1) : "—"}</td></tr>)}</tbody></table></div>
            <p>An upset is a team with the higher seed number beating the lower one.{upsets.backtest && ` Picking upsets this way makes a bracket look like a real March, not a more accurate one. Replayed on ${upsets.backtest.tournaments} real tournaments, about ${Math.round(upsets.backtest.upset_pick_precision * 100)}% of the upsets it picked happened, and it got ${upsets.backtest.correct_picks_per_bracket.thresholds} of 63 games right per bracket against ${upsets.backtest.correct_picks_per_bracket.favorite} for always picking the favorite.`}</p>
        </>}
    </>;
}

function ProjectedField({ bracket }) {
    const opening = new Set(bracket.first_four.flatMap((game) => game.teams.map((team) => team.team)));
    const bySeed = (a, b) => a.seed - b.seed || (a.selection_rank ?? 999) - (b.selection_rank ?? 999);
    const autos = bracket.field.filter((team) => team.bid_type === "auto").sort(bySeed);
    const large = bracket.field.filter((team) => team.bid_type === "at-large").sort(bySeed);
    const bubble = [["Last four in", bracket.last_four_in], ["First four out", bracket.first_four_out], ["Next four out", bracket.next_four_out]].filter(([, teams]) => teams?.length);
    return <>
        <BidList title="Automatic bids" teams={autos} opening={opening} caption="One per conference: the recorded tournament champion when known, otherwise that league’s best-ranked team." />
        <BidList title="At-large bids" teams={large} opening={opening} caption="The highest-ranked teams that didn’t earn an automatic bid." />
        {bubble.length > 0 && <section className="mt-10"><SectionHeading title="The bubble" caption="Just inside and just outside the field" />
            <div className="grid gap-3 md:grid-cols-3">{bubble.map(([label, teams]) => <div key={label} className="card p-4"><p className="mb-3 text-[13px] font-medium text-slate-400">{label}</p><div className="space-y-2.5">{teams.map((team) => <div key={team.team} className="flex items-center gap-2.5"><TeamMark name={team.team} src={team.logo_url} size="h-6 w-6" /><span className="min-w-0 flex-1 truncate text-[14px] text-slate-100">{team.team}</span><span className="text-[12px] tabular-nums text-slate-500">{team.kenpom_rank ? `KP ${team.kenpom_rank}` : ""}</span></div>)}</div></div>)}</div>
        </section>}
    </>;
}

export default function Bracketology() {
    const [mode, setMode] = useState("projection");
    const [view, setView] = useState("bracket");
    const [selectedRegion, setSelectedRegion] = useState("East");
    const { data, loading, error } = useApi(mode === "watch" ? null : "/bracket/tournament");
    const bracket = data?.[mode];
    const projected = mode === "projection";
    const regions = bracket ? (projected ? bracket.region_names : bracket.regions) : [];
    const region = regions.includes(selectedRegion) ? selectedRegion : regions[0];
    const field = bracket?.field || [];

    return <PageShell>
        <PageHeading title="Bracket" description="The pre-tournament field projection beside the actual NCAA tournament, following the season and date you’re viewing." />
        <Tabs label="Tournament perspective" panelId="bracket-panel" value={mode} onChange={setMode} className="mb-8" items={[{ key: "projection", label: "Projected bracket" }, { key: "actual", label: "Actual tournament" }, { key: "watch", label: "Teams to watch" }]} />
        {mode === "watch" ? <div role="tabpanel" id="bracket-panel" aria-labelledby="watch-tab"><TeamsToWatch /></div> : <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={8} />}>{data && <div role="tabpanel" id="bracket-panel" aria-labelledby={`${mode}-tab`}>
            {!bracket ? <EmptyState title={projected ? "Projection not available yet" : "Tournament field not available yet"}>
                <p>{projected ? data.projection_message : data.actual_message}</p>
                <p className="mt-2 text-[13px] text-slate-500">Choose a later date in {data.season} or switch to a completed season.</p>
            </EmptyState> : <>
                <StatGrid className="mb-5 grid-cols-1 sm:grid-cols-3">
                    {projected ? <Metric label="Field" value={`${bracket.format.size} teams`} detail={`${bracket.auto_count} automatic · ${bracket.at_large_count} at-large · ${bracket.format.opening_round_teams} in the ${bracket.format.opening_round_name}`} /> : <Metric label="Season" value={data.season} />}
                    <Metric label={projected ? "Rankings through" : "Results through"} value={formatDate(projected ? bracket.through_date : data.as_of)} />
                    <Metric label={projected ? "Model data frozen" : "Completed NCAA games"} value={projected ? formatDate(bracket.cutoff_date) : `${bracket.completed_games} / ${bracket.games.length}`} />
                </StatGrid>
                <div className="callout mb-10"><Info aria-hidden="true" size={17} strokeWidth={2} />{projected ? <div><p>{bracket.model_method} · Neutral-site scores and winners simulated through the championship.</p><p className="mt-1 text-[13px] text-slate-500">{bracket.has_net ? "Ordered by KenPom and the AP poll, refined by the published NET and Quadrant results." : "NET isn’t published yet, so the field is ordered by KenPom and the AP poll."} Field, seeding, regions, and national pairings are estimates. Predictions stay frozen as results come in.</p></div> : <p>Official NCAA tournament matchups and scores. Select a completed matchup to open its box score.</p>}</div>
                <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
                    <Segmented label="Bracket region" value={region} onChange={setSelectedRegion} options={regions.map((name) => [name, name])} />
                    <Segmented size="sm" label="Bracket view" value={view} onChange={setView} options={[["bracket", "Bracket"], ["field", projected ? "Bids and bubble" : "Full field"]]} />
                </div>
                {view === "bracket" ? <><TournamentBracket data={bracket} region={region} projected={projected} />{projected && bracket.odds?.length > 0 && <TitleOdds odds={bracket.odds} />}</> : projected ? <ProjectedField bracket={bracket} /> : <div className="stat-grid stagger sm:grid-cols-2 lg:grid-cols-4">{field.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="flex min-w-0 items-center gap-3 px-4 py-3 transition-colors hover:!bg-raised"><span className="w-5 text-right text-[13px] font-semibold tabular-nums text-slate-500">{team.seed}</span><TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" /><span className="min-w-0 truncate text-[14px] font-medium text-slate-100">{team.team}</span></Link>)}</div>}
                <Disclosure summary="Sources and methodology" className="mt-14 border-t border-line pt-6">
                    {projected ? <><ProjectionNotes bracket={bracket} />{bracket.source_url && <p><a href={bracket.source_url} className="link">Historical NET source</a></p>}</> : <><p>Tournament membership, seeds, rounds, and regions come from the season’s tournament bracket, not from AP ranks or a March date filter. Source games are matched to stored box scores using their date and both teams with name mappings applied.</p><p><a href={bracket.source_url} className="link">Tournament source</a></p></>}
                </Disclosure>
            </>}
        </div>}</DataState>}
    </PageShell>;
}
