/**
 * The Season Forecast on the phone: who wins it all, the bracket a region and round at a time, the field by seed
 * line with the bubble, the host cities and who plays there, and each conference's tournament.
 */
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { TeamColor } from "../../context/TeamColorsContext";
import { formatDate, formatShortDate } from "../../lib/formatters";
import { finalRounds, firstSites, pct, projectedRecord, regionRounds, seedLines, tournamentSites } from "../../tv/forecast";
import { conferenceOrder } from "../../tv/tvGames";
import { Empty, Logo, Section, Segmented, Skeleton, Title } from "../ui";

const TABS = [["odds", "Odds"], ["bracket", "Bracket"], ["field", "Field"], ["sites", "Sites"], ["conferences", "Conf."]];
const FINAL_FOUR = "Final Four";
const teamPath = (team) => `/teams/${encodeURIComponent(team)}`;

function useParam(name, fallback) {
    const [params, setParams] = useSearchParams();
    const value = params.get(name) || fallback;
    const set = (next) => setParams((current) => { const copy = new URLSearchParams(current); copy.set(name, next); return copy; }, { replace: true });
    return [value, set];
}

function Matchup({ game }) {
    const winner = game.winner?.team;
    return <div className="px-3.5 py-2">{game.site && <p className="mb-0.5 truncate text-[12px] text-[var(--ph-dim)]">{formatShortDate(game.site.date)} · {game.site.city}, {game.site.venue}</p>}{game.teams.map((team) => {
        const picked = team.team === winner;
        return <div key={team.team} className={`flex items-center gap-2.5 py-[3px] text-[14.5px] ${picked ? "font-semibold" : "text-[var(--ph-muted)] opacity-75"}`}>
            <span className="w-5 text-right text-[12px] ph-num text-[var(--ph-dim)]">{team.seed}</span>
            <Logo name={team.team} src={team.logo_url} size={20} />
            <span className="min-w-0 flex-1 truncate">{team.team}</span>
            {picked && team.win_prob != null && <span className="text-[12.5px] ph-num text-[var(--ph-muted)]">{pct(team.win_prob)}</span>}
        </div>;
    })}</div>;
}

function Odds({ projection }) {
    const odds = projection.odds || [];
    const best = odds[0]?.champion || 1;
    const { champion } = finalRounds(projection.games);
    const chance = champion && odds.find((row) => row.team === champion.team);
    return <>
        {champion && <TeamColor team={champion.team} className="block"><Link to={teamPath(champion.team)} className="ph-hero court-matchup flex items-center gap-4" style={{ "--viz-home": "var(--color-surface)" }}>
            <Logo name={champion.team} src={champion.logo_url} size={70} plate />
            <div className="min-w-0">
                <p className="court-label text-[11.5px] opacity-80">Projected champion</p>
                <p className="court-display my-1 truncate pr-1 text-[36px] uppercase">{champion.team}</p>
                {chance && <p className="text-[13.5px] text-[var(--ph-muted)]"><b className="text-[var(--ph-text)]">{pct(chance.champion)}</b> title · <b className="text-[var(--ph-text)]">{pct(chance.final_four)}</b> Final Four</p>}
            </div>
        </Link></TeamColor>}
        <Section title="Who wins it all" caption="Final Four · Title">
            <ol className="ph-list">{odds.slice(0, 16).map((team) => <li key={team.team}><Link to={teamPath(team.team)} className="ph-row ph-press">
                <span className="w-5 text-right text-[12.5px] font-semibold ph-num text-[var(--ph-dim)]">{team.seed}</span>
                <Logo name={team.team} src={team.logo_url} size={24} />
                <span className="min-w-0 flex-1"><span className="block truncate text-[15px] font-semibold">{team.team}</span>
                    <span aria-hidden="true" className="mt-1 block h-[4px] overflow-hidden rounded-full bg-[var(--ph-surface-2)]"><span className="block h-full rounded-full bg-[var(--color-accent)]" style={{ width: `${Math.max(3, (team.champion / best) * 100)}%` }} /></span></span>
                <span className="w-11 text-right text-[13px] ph-num text-[var(--ph-muted)]">{pct(team.final_four)}</span>
                <span className="w-11 text-right text-[15px] font-bold ph-num">{pct(team.champion)}</span>
            </Link></li>)}</ol>
        </Section>
    </>;
}

function Bracket({ projection }) {
    const regions = [...(projection.region_names || []), FINAL_FOUR];
    const [region, setRegion] = useParam("region", regions[0]);
    const { semis, final, champion } = finalRounds(projection.games);
    return <>
        <div role="tablist" aria-label="Region" className="ph-chips mb-2">
            {regions.map((name) => <button key={name} type="button" role="tab" aria-selected={name === region} className="ph-chip" onClick={() => setRegion(name)}>{name}</button>)}
        </div>
        {region === FINAL_FOUR ? <>
            <Section title="National semifinals"><div className="ph-list">{semis.map((game) => <Matchup key={game.id} game={game} />)}</div></Section>
            {final && <Section title="Championship"><div className="ph-list"><Matchup game={final} /></div></Section>}
            {champion && <div className="mt-6 flex flex-col items-center text-center"><Logo name={champion.team} src={champion.logo_url} size={72} plate /><p className="court-label mt-3 text-[12px] text-[var(--color-accent)]">Champion</p><p className="court-display mt-1 text-[36px] uppercase">{champion.team}</p></div>}
        </> : regionRounds(projection.games, region).map((column) => <Section key={column.round} title={column.name}>
            <div className="ph-list">{column.games.map((game) => <Matchup key={game.id} game={game} />)}</div>
        </Section>)}
    </>;
}

function Field({ projection }) {
    const bubble = [["Last four in", projection.last_four_in], ["First four out", projection.first_four_out], ["Next four out", projection.next_four_out]].filter(([, teams]) => teams?.length);
    const sites = firstSites(projection);
    return <>
        <ol className="ph-list">{seedLines(projection.field).map((line) => <li key={line.seed} className="flex gap-3 px-3.5 py-3">
            <span className={`court-display w-6 flex-none pt-1 text-right text-[25px] ${line.seed <= 3 ? "text-[var(--color-accent)]" : "text-[var(--ph-dim)]"}`}>{line.seed}</span>
            <span className="grid min-w-0 flex-1 grid-cols-2 gap-x-3 gap-y-2">{line.teams.map((team) => <Link key={team.team} to={teamPath(team.team)} className="flex min-w-0 items-center gap-2">
                <Logo name={team.team} src={team.logo_url} size={20} /><span className="min-w-0"><span className="block truncate text-[14px] font-medium">{team.team}</span>{team.region && <span className="block truncate text-[12px] text-[var(--ph-dim)]">{[team.region, sites[team.team]?.city].filter(Boolean).join(" · ")}</span>}</span>
            </Link>)}</span>
        </li>)}</ol>
        {bubble.map(([label, teams]) => <Section key={label} title={label}>
            <div className="ph-list">{teams.map((team) => <Link key={team.team} to={teamPath(team.team)} className="ph-row ph-press">
                <Logo name={team.team} src={team.logo_url} size={26} /><span className="min-w-0 flex-1 truncate text-[15px] font-semibold">{team.team}</span>
                {team.seed ? <span className="text-[13px] ph-num text-[var(--ph-dim)]">{team.seed}</span> : null}
            </Link>)}</div>
        </Section>)}
    </>;
}

/** The projected tournament by host city: who plays there, and when. */
function Sites({ projection }) {
    const sites = tournamentSites(projection);
    if (!sites.length) return <Empty title="No sites yet">Teams get their projected cities once the forecast can place the whole field.</Empty>;
    return <>
        <p className="ph-sub">Hosts and dates are the NCAA’s. Who plays where is projected.</p>
        {sites.map((site) => <article key={site.city} className="ph-card mt-3 p-4">
            <h2 className="court-display text-[28px] uppercase">{site.city}</h2>
            <p className="mt-1 text-[13.5px] text-[var(--ph-muted)]">{site.venue}{site.host ? ` · hosted by ${site.host}` : ""}</p>
            {site.days.map((day) => <div key={day.date + day.round} className="mt-3 border-t border-[var(--ph-line)] pt-2.5">
                <p className="flex justify-between text-[13px] font-semibold"><span className="text-[var(--color-accent)]">{day.round}</span><span className="text-[var(--ph-muted)]">{formatShortDate(day.date)}</span></p>
                <ul className="mt-1.5 space-y-1.5">{day.games.map((game) => <li key={game.id} className="grid grid-cols-2 gap-2 text-[14px]">
                    {game.teams.map((team) => <span key={team.team} className="flex min-w-0 items-center gap-1.5"><span className="w-5 flex-none text-right text-[12px] ph-num text-[var(--ph-dim)]">{team.seed}</span><Logo name={team.team} src={team.logo_url} size={18} /><span className="truncate">{team.team}</span></span>)}
                </li>)}</ul>
            </div>)}
        </article>)}
    </>;
}

function Conferences({ projection }) {
    const all = projection.conference_tournaments || [];
    const leagues = conferenceOrder(all.map((item) => item.conference)).map((name) => all.find((item) => item.conference === name));
    const [name, setName] = useParam("conference", leagues[0]?.conference);
    const league = leagues.find((item) => item.conference === name) || leagues[0];
    if (!league) return <Empty title="No conference tournaments yet" />;
    const champion = league.odds?.find((row) => row.team === league.champion);
    const best = league.odds?.[0]?.champion || 1;
    return <>
        <div role="tablist" aria-label="Conference" className="ph-chips mb-4">
            {leagues.map((item) => <button key={item.conference} type="button" role="tab" aria-selected={item.conference === league.conference} className="ph-chip" onClick={() => setName(item.conference)}>{item.conference}</button>)}
        </div>
        {league.champion && <div className="ph-card flex items-center gap-3.5 p-4">
            <Logo name={league.champion} src={champion?.logo_url} size={50} plate />
            <div className="min-w-0"><p className="text-[12px] font-semibold text-[var(--ph-muted)]">{league.champion_recorded ? "Champion" : "Projected champion"} · {league.site}</p><p className="truncate text-[19px] font-bold">{league.champion}</p></div>
        </div>}
        <Section title="Chance to win the tournament">
            <ol className="ph-list">{(league.odds || []).slice(0, 8).map((row) => <li key={row.team} className="ph-row">
                <Logo name={row.team} src={row.logo_url} size={22} />
                <span className="min-w-0 flex-1"><span className="block truncate text-[14.5px] font-medium">{row.team}</span>
                    <span aria-hidden="true" className="mt-1 block h-[4px] overflow-hidden rounded-full bg-[var(--ph-surface-2)]"><span className="block h-full rounded-full bg-[var(--color-accent)]" style={{ width: `${Math.max(3, (row.champion / best) * 100)}%` }} /></span></span>
                <span className="w-11 text-right text-[14px] font-bold ph-num">{pct(row.champion)}</span>
            </li>)}</ol>
        </Section>
        <Section title="Projected standings" caption="Overall (conf.)">
            <ol className="ph-list">{(league.standings || []).map((row) => <li key={row.team} className={`ph-row ${row.seed ? "" : "opacity-50"}`}>
                <span className="w-5 text-right text-[12.5px] font-semibold ph-num text-[var(--ph-dim)]">{row.finish}</span>
                <Logo name={row.team} src={row.logo_url} size={22} />
                <span className="min-w-0 flex-1 truncate text-[14.5px] font-medium">{row.team}</span>
                <span className="text-[13.5px] ph-num">{projectedRecord(row.record)} <span className="text-[var(--ph-dim)]">({projectedRecord(row.conference_record)})</span></span>
            </li>)}</ol>
        </Section>
    </>;
}

export default function Forecast() {
    const [tab, setTab] = useParam("tab", "odds");
    const { data, loading, error, refresh } = useApi("/bracket/tournament");
    const projection = data?.projection;
    return <>
        <Title title="Season Forecast" sub={projection?.through_date ? `Results through ${formatDate(projection.through_date)}` : null} />
        <Segmented label="Forecast" value={tab} onChange={setTab} options={TABS} className="mb-4" />
        {loading && !data ? <Skeleton height={500} />
            : error && !data ? <Empty title="Couldn’t load the forecast" onRetry={refresh}>{error}</Empty>
            : !projection ? <Empty title="No forecast yet">{data?.projection_message}</Empty>
            : tab === "bracket" ? <Bracket projection={projection} />
            : tab === "field" ? <Field projection={projection} />
            : tab === "sites" ? <Sites projection={projection} />
            : tab === "conferences" ? <Conferences projection={projection} />
            : <Odds projection={projection} />}
    </>;
}
