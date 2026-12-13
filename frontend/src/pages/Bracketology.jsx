import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Info } from "lucide-react";
import TeamsToWatch from "../components/bracket/TeamsToWatch";
import TitleMarket from "../components/bracket/TitleMarket";
import TournamentBracket from "../components/bracket/TournamentBracket";
import { FINAL_FOUR, readBracket } from "../lib/bracketBoard";
import BracketMatchup from "../components/bracket/BracketMatchup";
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
    return <section className="min-w-0">
        <SectionHeading title="Who wins it all" caption="Exact odds over every way the bracket can play out." />
        <div className="card list overflow-hidden">
            <div className="grid grid-cols-[1.25rem_minmax(0,1fr)_3.5rem_3.5rem] items-center gap-3 px-4 py-2.5 text-[12px] font-medium text-slate-500 sm:grid-cols-[1.25rem_minmax(0,1fr)_5rem_3.5rem_3.5rem]"><span /><span>Team</span><span className="hidden sm:block" /><span className="text-right">Final Four</span><span className="text-right">Title</span></div>
            {top.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="list-row grid grid-cols-[1.25rem_minmax(0,1fr)_3.5rem_3.5rem] gap-3 sm:grid-cols-[1.25rem_minmax(0,1fr)_5rem_3.5rem_3.5rem]">
                <span className="text-right text-[13px] font-semibold tabular-nums text-slate-500">{team.seed}</span>
                <span className="flex min-w-0 items-center gap-3"><TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" /><span className="truncate text-[14px] font-medium text-slate-100">{team.team}</span></span>
                <span aria-hidden="true" className="meter hidden sm:block"><span style={{ width: `${Math.max(3, (team.champion / best) * 100)}%` }} /></span>
                <span className="text-right text-[14px] tabular-nums text-slate-300">{pct(team.final_four)}</span>
                <span className="text-right text-[14px] font-semibold tabular-nums text-slate-100">{pct(team.champion)}</span>
            </Link>)}
        </div>
    </section>;
}

// Double-digit seeds (10-16), the Cinderellas, by their chance to reach the Sweet 16.
function CinderellaOdds({ odds, games, cinderellas }) {
    const picked = new Set((games ?? []).filter((game) => game.round === 2 && (game.winner?.seed ?? 0) >= 10).map((game) => game.winner.team));
    const top = odds.filter((team) => (team.seed ?? 0) >= 10).sort((a, b) => b.sweet_16 - a.sweet_16 || b.final_four - a.final_four).slice(0, 12);
    if (!top.length) return null;
    const best = top[0].sweet_16 || 1;
    const caption = cinderellas?.expected != null
        ? `Double-digit seeds. The model expects ${cinderellas.expected.toFixed(1)} in the Sweet 16${cinderellas.historical_average != null ? `; real tournaments have averaged ${cinderellas.historical_average.toFixed(1)}` : ""}${cinderellas.tournaments_with_one != null ? `, with at least one in ${cinderellas.tournaments_with_one} of the last ${cinderellas.tournaments}` : ""}.`
        : "Double-digit seeds, by their chance to reach the Sweet 16.";
    return <section className="min-w-0">
        <SectionHeading title="Cinderella watch" caption={caption} />
        <div className="card list overflow-hidden">
            <div className="grid grid-cols-[1.25rem_minmax(0,1fr)_3.5rem_3.5rem_3.5rem] items-center gap-3 px-4 py-2.5 text-[12px] font-medium text-slate-500 sm:grid-cols-[1.25rem_minmax(0,1fr)_4rem_3.5rem_3.5rem_3.5rem]"><span /><span>Team</span><span className="hidden sm:block" /><span className="text-right">Sweet 16</span><span className="text-right">Elite 8</span><span className="text-right">Final Four</span></div>
            {top.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="list-row grid grid-cols-[1.25rem_minmax(0,1fr)_3.5rem_3.5rem_3.5rem] gap-3 sm:grid-cols-[1.25rem_minmax(0,1fr)_4rem_3.5rem_3.5rem_3.5rem]">
                <span className="text-right text-[13px] font-semibold tabular-nums text-slate-500">{team.seed}</span>
                <span className="flex min-w-0 items-center gap-3"><TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" /><span className="truncate text-[14px] font-medium text-slate-100">{team.team}</span>{picked.has(team.team) && <span className="badge badge-positive shrink-0" title="The projected bracket has this team in the Sweet 16">In bracket</span>}</span>
                <span aria-hidden="true" className="meter hidden sm:block"><span style={{ width: `${Math.max(3, (team.sweet_16 / best) * 100)}%` }} /></span>
                <span className="text-right text-[14px] font-semibold tabular-nums text-slate-100">{pct(team.sweet_16)}</span>
                <span className="text-right text-[14px] tabular-nums text-slate-300">{pct(team.elite_8)}</span>
                <span className="text-right text-[14px] tabular-nums text-slate-300">{pct(team.final_four)}</span>
            </Link>)}
        </div>
    </section>;
}

function BracketOdds({ bracket }) {
    return <div className="mt-14 grid gap-10 xl:grid-cols-2">
        <TitleOdds odds={bracket.odds} />
        <CinderellaOdds odds={bracket.odds} games={bracket.games} cinderellas={bracket.uncertainty?.upset_quota?.cinderellas} />
    </div>;
}

// The projection with one strategy's bracket in place of the main one (picks, champion, counts and expected points).
function withStrategy(projection, key) {
    if (!projection?.strategies) return projection;
    const chosen = projection.strategies[key] ?? projection.strategies[projection.strategy_order?.[0]];
    if (!chosen) return projection;
    return { ...projection, games: chosen.games, champion: chosen.champion, selected_strategy: chosen.key,
        uncertainty: { ...projection.uncertainty, expected_points: chosen.expected_points, rounds: chosen.rounds, upset_quota: chosen.upset_quota, upset_watch: chosen.upset_watch } };
}

// One conference tournament at a time, stepped through with the arrows (or the keyboard's left and right keys).
function ConferenceTournaments({ items }) {
    const [index, setIndex] = useState(0);
    const count = items.length;
    const step = (delta) => setIndex((current) => (current + delta + count) % count);
    const league = items[Math.min(index, count - 1)];
    const rounds = league.round_names.map((name, i) => ({ name, games: league.games.filter((game) => game.round === i + 1) }));
    const arrow = "inline-flex h-9 w-9 items-center justify-center rounded-full border border-line text-slate-300 transition-colors hover:bg-raised hover:text-slate-100";
    return <section onKeyDown={(event) => { if (event.key === "ArrowLeft") step(-1); if (event.key === "ArrowRight") step(1); }}>
        <div className="mb-6 flex items-center justify-between gap-4">
            <button type="button" className={arrow} onClick={() => step(-1)} aria-label={`Previous conference: ${items[(index - 1 + count) % count].conference}`}><ChevronLeft size={18} /></button>
            <div className="min-w-0 text-center" aria-live="polite">
                <p className="text-[12px] font-medium text-slate-500">{index + 1} of {count}</p>
                <h2 className="truncate text-xl font-semibold tracking-[-0.01em] text-slate-100">{league.conference} tournament</h2>
                <p className="mt-1 text-[13px] text-slate-400">{league.qualifiers === league.members ? `All ${league.members} teams` : `${league.qualifiers} of ${league.members} teams`} · {league.format}{league.entries.length ? ` (${league.entries.join("; ")})` : ""}{league.reseeded ? " · reseeded" : ""} · {league.site}</p>
                {league.note && <p className="mt-1 text-[12px] text-slate-500">{league.note}.</p>}
            </div>
            <button type="button" className={arrow} onClick={() => step(1)} aria-label={`Next conference: ${items[(index + 1) % count].conference}`}><ChevronRight size={18} /></button>
        </div>
        <div className="mb-10 grid gap-8 lg:grid-cols-2">
            <div className="table-wrap"><table className="data-table data-table-compact">
                <thead><tr><th>Projected standings</th><th className="num">Overall (conference)</th><th className="num">Tournament seed</th></tr></thead>
                <tbody>{(league.standings ?? []).map((row) => <tr key={row.team} className={row.seed ? undefined : "text-slate-500"}>
                    <td><span className="flex min-w-0 items-center gap-2.5"><span className="w-5 shrink-0 text-right tabular-nums text-slate-500">{row.finish}</span><TeamMark name={row.team} src={row.logo_url} size="h-5 w-5" /><span className="truncate text-slate-200">{row.team}</span></span></td>
                    <td className="num">{record(row.record)} <span className="text-slate-500">({record(row.conference_record)})</span></td>
                    <td className="num">{row.seed ?? "Out"}</td></tr>)}</tbody>
            </table></div>
            <div className="table-wrap self-start"><table className="data-table data-table-compact">
                <thead><tr><th>Chance to win the tournament</th><th className="num">Seed</th><th className="num">Chance</th></tr></thead>
                <tbody>{league.odds.slice(0, 8).map((row) => <tr key={row.team}><td className="text-slate-300">{row.team}</td><td className="num">{row.seed ?? "—"}</td><td className="num strong">{pct(row.champion)}</td></tr>)}</tbody>
            </table></div>
        </div>
        <div className="overflow-x-auto pb-2"><div className="flex min-w-max gap-4">
            {rounds.map((round) => <div key={round.name} className="flex w-64 shrink-0 flex-col">
                <p className="mb-3 text-[13px] font-medium text-slate-400">{round.name}</p>
                <div className="flex flex-1 flex-col justify-around gap-3">{round.games.map((game) => <BracketMatchup key={game.id} game={game} projected />)}</div>
            </div>)}
            {league.champion && <div className="flex w-52 shrink-0 flex-col items-center justify-center text-center">
                <p className="text-[13px] font-medium text-slate-400">Projected champion</p>
                <div className="mt-4"><TeamMark name={league.champion} src={league.odds.find((row) => row.team === league.champion)?.logo_url} size="h-14 w-14" /></div>
                <p className="mt-3 text-lg font-semibold text-slate-100">{league.champion}</p>
                <p className="mt-1 text-[12px] text-slate-500">{league.champion_recorded ? "Champion, automatic bid" : `No. ${league.standings?.find((row) => row.team === league.champion)?.seed ?? "—"} seed · takes the automatic bid`}</p>
            </div>}
        </div></div>
    </section>;
}

// Projected records hold expected wins (14.5-3.5). Rounding wins and losses separately can show a game too many
// (15-4), so round the games and the wins, and the losses are what is left.
const record = ([wins, losses]) => { const games = Math.round(wins + losses); const w = Math.min(games, Math.round(wins)); return `${w}-${games - w}`; };

const ODDS_COLUMNS = [
    ["make_field", "Make field"], ["auto_bid", "Auto bid"], ["at_large", "At-large"],
    ["round_of_64", "Round of 64"], ["round_of_32", "Round of 32"], ["sweet_16", "Sweet 16"],
    ["elite_8", "Elite 8"], ["final_four", "Final Four"], ["champion", "Champion"],
];

// Every Division I team's chance to reach each round, sortable by any column.
function TeamOddsTable({ rows: raw }) {
    const [sort, setSort] = useState({ key: "champion", desc: true });
    const rows = raw.map((row) => ({ ...row, projected_wins: row.projected_record?.[0] }));
    // Lower is better for ranks: the first click sorts them ascending.
    const ascendingFirst = new Set(["rank", "seed", "net_now", "projected_net"]);
    const sorted = [...rows].sort((a, b) => {
        const [x, y] = [a[sort.key], b[sort.key]];
        const order = typeof x === "string" || typeof y === "string"
            ? String(x ?? "").localeCompare(String(y ?? ""))
            : (x ?? (sort.desc ? -Infinity : Infinity)) - (y ?? (sort.desc ? -Infinity : Infinity));
        return (sort.desc ? -order : order) || (a.rank ?? 999) - (b.rank ?? 999);
    });
    const toggle = (key, numeric) => setSort((current) => current.key === key ? { key, desc: !current.desc } : { key, desc: numeric && !ascendingFirst.has(key) });
    const header = (key, label, numeric = true) => <th key={key} className={numeric ? "num" : undefined} aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : "none"}>
        <button type="button" onClick={() => toggle(key, numeric)} className={`inline-flex items-center gap-1 font-medium hover:text-slate-100 ${sort.key === key ? "text-slate-100" : ""}`}>
            {label}<span aria-hidden="true" className="w-2 text-[10px]">{sort.key === key ? (sort.desc ? "▼" : "▲") : ""}</span>
        </button>
    </th>;
    const cell = (value) => value >= 1 ? "100%" : value ? pct(value) : "—";
    return <section>
        <SectionHeading title="Every team’s odds" caption={`All ${rows.length} Division I teams. Projected record and wins above bubble (WAB) are the projected season through each team’s conference tournament. NET is the published NET, or an estimate (efficiency rank, WAB and record, fit on 2025-26 Selection Sunday) until it comes out; Proj. NET is the Selection Sunday estimate the quadrants and seed list use, blending in the real NET as the season is played. The odds come from thousands of simulated seasons: every remaining game, each conference tournament for the automatic bid, at-large selection on wins above bubble and team quality, and the Opening Round. Round of 64 counts Opening Round teams only when they win that game; later rounds follow from the team’s likely seed line. Select a column to sort.`} />
        <div className="table-wrap"><table className="data-table data-table-compact min-w-[1320px]">
            <thead><tr>{header("rank", "Rank")}{header("team", "Team", false)}{header("seed", "Seed")}{header("conference", "Conference", false)}{header("projected_wins", "Proj. record")}{header("projected_wab", "Proj. WAB")}{header("net_now", "NET")}{header("projected_net", "Proj. NET")}{ODDS_COLUMNS.map(([key, label]) => header(key, label))}</tr></thead>
            <tbody>{sorted.map((row) => <tr key={row.team} className={row.in_field ? undefined : "text-slate-500"}>
                <td className="num">{row.rank ?? "—"}</td>
                <td><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex min-w-0 items-center gap-2.5 hover:text-slate-100"><TeamMark name={row.team} src={row.logo_url} size="h-5 w-5" /><span className={`truncate ${row.in_field ? "text-slate-200" : ""}`}>{row.team}</span></Link></td>
                <td className="num">{row.seed ?? "—"}</td>
                <td className="truncate">{row.conference ?? "—"}{row.projected_champion ? <span className="badge ml-2" title="Projected conference tournament champion">Champ</span> : null}</td>
                <td className="num">{row.projected_record ? record(row.projected_record) : "—"}</td>
                <td className="num">{row.projected_wab == null ? "—" : `${row.projected_wab > 0 ? "+" : ""}${row.projected_wab.toFixed(1)}`}</td>
                <td className="num" title={row.net_now_estimated ? "Estimated: the NET isn’t published yet" : "Published NET"}>{row.net_now ?? "—"}{row.net_now != null && row.net_now_estimated ? <span className="ml-0.5 text-[10px] text-slate-500">est.</span> : null}</td>
                <td className="num">{row.projected_net ?? "—"}</td>
                {ODDS_COLUMNS.map(([key]) => <td key={key} className={`num${key === sort.key ? " strong" : ""}`}>{cell(row[key])}</td>)}
            </tr>)}</tbody>
        </table></div>
    </section>;
}

function ProgramHistory({ history }) {
    const rows = Object.entries(history).sort(([, a], [, b]) => (b.school.weighted_wins ?? 0) - (a.school.weighted_wins ?? 0)).slice(0, 16);
    return <div className="table-wrap"><table className="data-table data-table-compact min-w-[560px]"><thead><tr><th>Program history</th><th className="num">Weighted wins</th><th className="num">Wins, last 10 yrs</th><th className="num">Final Fours</th><th>Coach</th><th className="num">Coach apps · F4 · titles</th></tr></thead>
        <tbody>{rows.map(([team, row]) => <tr key={team}><td className="text-slate-300">{team}</td><td className="num strong">{(row.school.weighted_wins ?? 0).toFixed(1)}</td><td className="num">{row.school.wins_10 ?? 0}</td><td className="num">{row.school.final_fours ?? 0}</td><td className="text-slate-300">{row.coach?.coach ?? "—"}</td><td className="num">{row.coach ? `${row.coach.appearances} · ${row.coach.final_fours} · ${row.coach.titles}` : "—"}</td></tr>)}</tbody></table></div>;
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
            <p>Each game’s margin blends this site’s opponent-adjusted model with KenPom’s (KenPom carries more of it until teams have played more games) and becomes a win probability on a curve fit to every NCAA tournament game from {upsets.calibration_years[0]} to {upsets.calibration_years[1]} ({upsets.calibration_games.toLocaleString()} games, a {upsets.margin_sd_equivalent}-point single-game spread). Every team’s chance of reaching each round, including the title odds above, is computed exactly from those probabilities.</p>
            {upsets.preseason && <p>A preseason term adds {upsets.preseason.points_per_sqrt_vote.toFixed(2)} points of margin per square root of a team’s votes in the season’s first AP poll: a unanimous preseason No. 1 is worth about {upsets.preseason.unanimous_number_one_points.toFixed(1)} points over a team that started unranked. The preseason poll carries what one season’s efficiency numbers miss (returning talent, recruits, injuries that heal), so preseason-ranked teams beat their ratings in March and unranked overachievers fall short of theirs. Of about 80 features tested on every tournament since 2008, it was the only one that held up in every test, including tournaments held out of the fitting (log loss {upsets.preseason.log_loss.ratings_only} → {upsets.preseason.log_loss.with_preseason}); the program history below did not, so it is shown for context only.</p>}
            <p>The percentages are each team’s chance to win the game; from the second round on, the header gives the pick’s chance to reach that game and win it.</p>
            {bracket.program_history && <ProgramHistory history={bracket.program_history} />}
            {upsets.upset_watch?.length > 0 && <div className="table-wrap"><table className="data-table data-table-compact min-w-[420px]"><thead><tr><th>Upset watch</th><th>Round</th><th className="num">Underdog’s chance</th></tr></thead>
                <tbody>{upsets.upset_watch.map((row) => <tr key={`${row.round}-${row.underdog}`}><td className="text-slate-300">({row.underdog_seed}) {row.underdog} over ({row.favorite_seed}) {row.favorite}</td><td>{ROUND_NAMES[row.round]}</td><td className="num strong">{pct(row.underdog_win_prob)}</td></tr>)}</tbody></table></div>}
            <div className="table-wrap"><table className="data-table data-table-compact min-w-[420px]"><thead><tr><th>Round</th><th className="num">Games</th><th className="num">Upsets in this bracket</th><th className="num">Expected upsets</th><th className="num">Per tournament, 2008–25</th></tr></thead>
                <tbody>{upsets.rounds.filter((round) => round.round > 0 && round.round < 5).map((round) => <tr key={round.round}><td className="text-slate-300">{ROUND_NAMES[round.round]}</td><td className="num">{round.games}</td><td className="num strong">{round.upsets_picked}</td><td className="num">{round.expected_upsets.toFixed(1)}</td><td className="num">{round.historical_average != null ? round.historical_average.toFixed(1) : "—"}</td></tr>)}</tbody></table></div>
            {upsets.first_round_history?.length > 0 && <div className="table-wrap"><table className="data-table data-table-compact min-w-[420px]"><thead><tr><th>First-round pairing</th><th className="num">Historical upset rate</th></tr></thead>
                <tbody>{upsets.first_round_history.map((row) => <tr key={row.pairing}><td className="text-slate-300">{row.pairing.replace("-", " vs ")}</td><td className="num">{Math.round(row.raw_rate * 100)}% <span className="muted">({row.upsets} of {row.games})</span></td></tr>)}</tbody></table></div>}
            <p>An upset is a team with the higher seed number beating the lower one; the upset watch lists close calls the bracket did not take.{upsets.backtest?.best && ` Replayed on past tournaments, ${Math.round(upsets.backtest.best.first_round_upset_precision * 100)}% of the bracket’s first-round upset picks happened. Ratings alone, without the preseason term, averaged ${Math.round(upsets.backtest.ratings_max_ev.points)} points.`}</p>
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
        <BidList title="Automatic bids" teams={autos} opening={opening} caption={bracket.season_projection_method ? "One per conference: the projected conference tournament champion, or the real one once it is crowned." : "One per conference: the recorded tournament champion when known, otherwise that league’s best-ranked team."} />
        <BidList title="At-large bids" teams={large} opening={opening} caption={bracket.season_projection_method ? "The best projected Selection Sunday profiles (wins above bubble and quality) among teams without an automatic bid." : "The highest-ranked teams that didn’t earn an automatic bid."} />
        {bubble.length > 0 && <section className="mt-10"><SectionHeading title="The bubble" caption="Just inside and just outside the field" />
            <div className="grid gap-3 md:grid-cols-3">{bubble.map(([label, teams]) => <div key={label} className="card p-4"><p className="mb-3 text-[13px] font-medium text-slate-400">{label}</p><div className="space-y-2.5">{teams.map((team) => <div key={team.team} className="flex items-center gap-2.5"><TeamMark name={team.team} src={team.logo_url} size="h-6 w-6" /><span className="min-w-0 flex-1 truncate text-[14px] text-slate-100">{team.team}</span><span className="text-[12px] tabular-nums text-slate-500">{team.kenpom_rank ? `KP ${team.kenpom_rank}` : ""}</span></div>)}</div></div>)}</div>
        </section>}
    </>;
}

export default function Bracketology() {
    const [mode, setMode] = useState("projection");
    const [view, setView] = useState("bracket");
    const [strategy, setStrategy] = useState("best");
    const [selectedRegion, setSelectedRegion] = useState("West");
    const { data, loading, error } = useApi(mode === "watch" || mode === "market" ? null : "/bracket/tournament", {}, { readResponse: readBracket });
    const projected = mode === "projection";
    const bracket = projected ? withStrategy(data?.projection, strategy) : data?.[mode];
    const strategies = projected ? (data?.projection?.strategy_order ?? []).map((key) => data.projection.strategies[key]) : [];
    const regions = bracket ? (projected ? bracket.region_names : bracket.regions) : [];
    const region = regions.includes(selectedRegion) || selectedRegion === FINAL_FOUR ? selectedRegion : regions[0];
    const field = bracket?.field || [];

    return <PageShell>
        <PageHeading title="Season Forecast" description="The rest of the season played out: conference standings, conference tournaments, the NCAA tournament field and its bracket. Beside it, the actual tournament once it is set." />
        <Tabs label="Tournament perspective" panelId="bracket-panel" value={mode} onChange={setMode} className="mb-8" items={[{ key: "projection", label: "Forecast" }, { key: "actual", label: "Actual tournament" }, { key: "watch", label: "Teams to watch" }, { key: "market", label: "Title market" }]} />
        {mode === "market" ? <div role="tabpanel" id="bracket-panel" aria-labelledby="market-tab"><TitleMarket /></div> : mode === "watch" ? <div role="tabpanel" id="bracket-panel" aria-labelledby="watch-tab"><TeamsToWatch /></div> : <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={8} />}>{data && <div role="tabpanel" id="bracket-panel" aria-labelledby={`${mode}-tab`}>
            {!bracket ? <EmptyState title={projected ? "Projection not available yet" : "Tournament field not available yet"}>
                <p>{projected ? data.projection_message : data.actual_message}</p>
                <p className="mt-2 text-[13px] text-slate-500">Choose a later date in {data.season} or switch to a completed season.</p>
            </EmptyState> : <>
                {!projected && <>
                    <StatGrid className="mb-5 grid-cols-1 sm:grid-cols-3">
                        <Metric label="Season" value={data.season} />
                        <Metric label="Results through" value={formatDate(data.as_of)} />
                        <Metric label="Completed NCAA games" value={`${bracket.completed_games} / ${bracket.games.length}`} />
                    </StatGrid>
                    <div className="callout mb-10"><Info aria-hidden="true" size={17} strokeWidth={2} /><p>Official NCAA tournament matchups and scores. Select a completed matchup to open its box score.</p></div>
                </>}
                <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
                    {projected && strategies.length > 1 && view === "bracket" ? <Segmented label="Bracket strategy" value={bracket.selected_strategy} onChange={setStrategy} options={strategies.map((entry) => [entry.key, entry.label])} /> : <span />}
                    <Segmented size="sm" label="Bracket view" value={view} onChange={setView} options={projected ? [...(bracket.conference_tournaments?.length ? [["conferences", "Conferences"]] : []), ["field", "Field"], ["bracket", "Bracket"], ...(bracket.team_odds?.length ? [["odds", "Team odds"]] : [])] : [["bracket", "Bracket"], ["field", "Full field"]]} />
                </div>
                {view === "odds" && projected && bracket.team_odds?.length ? <TeamOddsTable rows={bracket.team_odds} /> : view === "conferences" && projected && bracket.conference_tournaments?.length ? <ConferenceTournaments items={bracket.conference_tournaments} /> : view === "bracket" ? <><TournamentBracket data={bracket} region={region} onRegionChange={setSelectedRegion} projected={projected} />{projected && bracket.odds?.length > 0 && <BracketOdds bracket={bracket} />}</> : projected ? <ProjectedField bracket={bracket} /> : <div className="stat-grid stagger sm:grid-cols-2 lg:grid-cols-4">{field.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="flex min-w-0 items-center gap-3 px-4 py-3 transition-colors hover:!bg-raised"><span className="w-5 text-right text-[13px] font-semibold tabular-nums text-slate-500">{team.seed}</span><TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" /><span className="min-w-0 truncate text-[14px] font-medium text-slate-100">{team.team}</span></Link>)}</div>}
                <Disclosure summary="Sources and methodology" className="mt-14 border-t border-line pt-6">
                    {projected ? <><ProjectionNotes bracket={bracket} />{bracket.source_url && <p><a href={bracket.source_url} className="link">Historical NET source</a></p>}</> : <><p>Tournament membership, seeds, rounds, and regions come from the season’s tournament bracket, not from AP ranks or a March date filter. Source games are matched to stored box scores using their date and both teams with name mappings applied.</p><p><a href={bracket.source_url} className="link">Tournament source</a></p></>}
                </Disclosure>
            </>}
        </div>}</DataState>}
    </PageShell>;
}
