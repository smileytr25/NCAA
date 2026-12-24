/**
 * The Season Forecast on the TV: the rest of the season played out (the projection behind the desktop's Season
 * Forecast page), in screen-sized tabs — who wins it all, the bracket a region at a time, the field by seed line
 * with the bubble, the host cities and who plays there, and each conference's tournament.
 */
import { useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { TeamColor } from "../../context/TeamColorsContext";
import { formatDate, formatShortDate } from "../../lib/formatters";
import { finalRounds, firstSites, pct, projectedRecord, regionRounds, seedLines, tournamentSites } from "../forecast";
import { conferenceOrder } from "../tvGames";
import { Logo, Message, Row, ScreenTitle, Skeleton, Tabs, TvLink } from "../ui";

const TABS = [["odds", "Title odds"], ["bracket", "Bracket"], ["field", "Field"], ["sites", "Sites"], ["conferences", "Conferences"]];
const FINAL_FOUR = "Final Four";

const teamPath = (team) => `/teams/${encodeURIComponent(team)}`;

/** One projected game: both teams, the pick in bold with its chance to win. */
function Matchup({ game, wide = false }) {
    const winner = game.winner?.team;
    return <div className={`rounded-[12px] bg-[var(--tv-surface-2)] px-3 py-1.5 ${wide ? "w-[230px]" : ""}`}>
        {game.teams.map((team) => {
            const picked = team.team === winner;
            return <div key={team.team} className={`flex items-center gap-2 py-[2px] text-[13px] ${picked ? "font-semibold" : "text-[var(--tv-muted)] opacity-75"}`}>
                <span className="w-5 flex-none text-right text-[12px] tv-num text-[var(--tv-dim)]">{team.seed}</span>
                <Logo name={team.team} src={team.logo_url} size={18} />
                <span className="min-w-0 flex-1 truncate">{team.team}</span>
                {picked && team.win_prob != null && <span className="flex-none text-[12px] tv-num text-[var(--tv-muted)]">{pct(team.win_prob)}</span>}
            </div>;
        })}
    </div>;
}

function Champion({ team, odds }) {
    const chance = odds?.find((row) => row.team === team.team);
    return <TeamColor team={team.team} className="block">
        <TvLink to={teamPath(team.team)} focusKey={`champion:${team.team}`} className="tv-hero court-matchup flex h-full flex-col items-center justify-center px-6 py-7 text-center" style={{ "--viz-home": "var(--color-surface)" }}>
            <p className="tv-eyebrow !text-[var(--tv-text)] opacity-80">Projected champion</p>
            <div className="mt-4"><Logo name={team.team} src={team.logo_url} size={96} plate /></div>
            <p className="court-display mt-4 text-[40px] uppercase">{team.team}</p>
            <p className="mt-1 text-[14px] text-[var(--tv-muted)]">No. {team.seed} seed{team.region ? ` · ${team.region}` : ""}</p>
            {chance && <p className="mt-4 text-[15px]"><span className="font-bold">{pct(chance.champion)}</span> <span className="text-[var(--tv-muted)]">to win it all ·</span> <span className="font-bold">{pct(chance.final_four)}</span> <span className="text-[var(--tv-muted)]">Final Four</span></p>}
        </TvLink>
    </TeamColor>;
}

function TitleOdds({ projection }) {
    const odds = projection.odds || [];
    const top = odds.slice(0, 10);
    const best = top[0]?.champion || 1;
    const { champion } = finalRounds(projection.games);
    const fourth = (projection.games || []).filter((game) => game.round === 4).map((game) => game.winner).filter(Boolean);
    const cinderellas = odds.filter((team) => (team.seed ?? 0) >= 10).sort((a, b) => b.sweet_16 - a.sweet_16).slice(0, 8);
    return <>
        <div className="grid grid-cols-[300px_minmax(0,1fr)] gap-4">
            {champion ? <Champion team={champion} odds={odds} /> : <div />}
            <section className="tv-panel">
                <div className="mb-2 flex items-baseline justify-between"><h2 className="tv-heading court-slash">Who wins it all</h2><span className="tv-caption">Final Four · Title</span></div>
                <ol>{top.map((team) => <li key={team.team}>
                    <TvLink to={teamPath(team.team)} focusKey={`odds:${team.team}`} className="tv-flat flex items-center gap-3 rounded-[10px] px-2 py-[5px]">
                        <span className="w-5 text-right text-[12.5px] font-semibold tv-num text-[var(--tv-dim)]">{team.seed}</span>
                        <Logo name={team.team} src={team.logo_url} size={22} />
                        <span className="w-[150px] truncate text-[14.5px] font-semibold">{team.team}</span>
                        <span aria-hidden="true" className="h-[6px] flex-1 overflow-hidden rounded-full bg-[var(--tv-surface-2)]"><span className="block h-full rounded-full bg-[var(--color-accent)]" style={{ width: `${Math.max(3, (team.champion / best) * 100)}%` }} /></span>
                        <span className="w-12 text-right text-[13.5px] tv-num text-[var(--tv-muted)]">{pct(team.final_four)}</span>
                        <span className="w-12 text-right text-[14.5px] font-bold tv-num">{pct(team.champion)}</span>
                    </TvLink>
                </li>)}</ol>
            </section>
        </div>
        {fourth.length > 0 && <Row title="Projected Final Four">{fourth.map((team) => <TvLink key={team.team} to={teamPath(team.team)} focusKey={`f4:${team.team}`} className="tv-card flex w-[196px] flex-none items-center gap-3 px-4 py-3.5">
            <Logo name={team.team} src={team.logo_url} size={36} />
            <span className="min-w-0"><span className="block truncate text-[15px] font-semibold">{team.team}</span><span className="block text-[12.5px] text-[var(--tv-dim)]">No. {team.seed} · {team.region}</span></span>
        </TvLink>)}</Row>}
        {cinderellas.length > 0 && <Row title="Cinderella watch" caption="Double-digit seeds, by their chance to reach the Sweet 16">{cinderellas.map((team) => <TvLink key={team.team} to={teamPath(team.team)} focusKey={`cin:${team.team}`} className="tv-card flex w-[220px] flex-none items-center gap-3 px-4 py-3.5">
            <Logo name={team.team} src={team.logo_url} size={36} />
            <span className="min-w-0 flex-1"><span className="block truncate text-[15px] font-semibold">{team.team}</span><span className="block text-[12.5px] text-[var(--tv-dim)]">No. {team.seed} seed</span></span>
            <span className="text-[17px] font-bold tv-num">{pct(team.sweet_16)}</span>
        </TvLink>)}</Row>}
    </>;
}

function Bracket({ projection }) {
    const [params, setParams] = useSearchParams();
    const regions = [...(projection.region_names || []), FINAL_FOUR];
    const region = regions.includes(params.get("region")) ? params.get("region") : regions[0];
    const choose = (name) => setParams((current) => { const next = new URLSearchParams(current); next.set("region", name); return next; }, { replace: true });
    const { semis, final, champion } = finalRounds(projection.games);
    return <>
        <Tabs label="Region" value={region} onChange={choose} options={regions.map((name) => [name, name])} className="mb-4" focusPrefix="region" />
        {region === FINAL_FOUR
            ? <div className="tv-panel tv-focusable tv-flat flex items-center justify-center gap-10 py-10" tabIndex={0} data-focus-key="panel:final-four">
                <div className="flex flex-col gap-6"><p className="tv-caption text-center">National semifinals{semis[0]?.site ? ` · ${formatShortDate(semis[0].site.date)}` : ""}</p>{semis.map((game) => <Matchup key={game.id} game={game} wide />)}</div>
                {final && <div className="flex flex-col gap-3"><p className="tv-caption text-center">Championship{final.site ? ` · ${formatShortDate(final.site.date)}, ${final.site.city}` : ""}</p><Matchup game={final} wide /></div>}
                {champion && <div className="flex flex-col items-center text-center">
                    <p className="tv-eyebrow">Champion</p>
                    <div className="mt-3"><Logo name={champion.team} src={champion.logo_url} size={80} plate /></div>
                    <p className="court-display mt-3 text-[32px] uppercase">{champion.team}</p>
                </div>}
            </div>
            : <div className="tv-panel tv-focusable tv-flat grid grid-cols-4 gap-3 !py-4" tabIndex={0} data-focus-key={`panel:region:${region}`}>
                {regionRounds(projection.games, region).map((column) => <div key={column.round} className="flex min-w-0 flex-col">
                    <p className="mb-2 flex items-baseline justify-between gap-2"><span className="court-display text-[18px] uppercase text-[var(--color-accent)]">{column.name}</span>{column.round >= 3 && column.games[0].site && <span className="truncate text-[12px] text-[var(--tv-dim)]">{column.games[0].site.city}</span>}</p>
                    <div className="flex flex-1 flex-col justify-around gap-1.5">{column.games.map((game) => <Matchup key={game.id} game={game} />)}</div>
                </div>)}
            </div>}
    </>;
}

function Field({ projection }) {
    const lines = seedLines(projection.field);
    const sites = firstSites(projection);
    const bubble = [["Last four in", projection.last_four_in], ["First four out", projection.first_four_out], ["Next four out", projection.next_four_out]].filter(([, teams]) => teams?.length);
    return <>
        <div className="tv-panel tv-focusable tv-flat" tabIndex={0} data-focus-key="panel:field">
            <ol>{lines.map((line) => <li key={line.seed} className="flex items-center gap-4 border-t border-[var(--tv-line)] py-[7px] first:border-t-0">
                <span className={`court-display w-7 flex-none text-right text-[26px] ${line.seed <= 3 ? "text-[var(--color-accent)]" : "text-[var(--tv-dim)]"}`}>{line.seed}</span>
                <span className="grid min-w-0 flex-1 grid-cols-4 gap-3">{line.teams.slice(0, 4).map((team) => <span key={team.team} className="flex min-w-0 items-center gap-2">
                    <Logo name={team.team} src={team.logo_url} size={24} />
                    <span className="min-w-0"><span className="block truncate text-[14.5px] font-medium">{team.team}</span>
                        {team.region && <span className="block truncate text-[12px] text-[var(--tv-dim)]">{[team.region, sites[team.team]?.city].filter(Boolean).join(" · ")}</span>}</span>
                </span>)}</span>
            </li>)}</ol>
        </div>
        {bubble.length > 0 && <section className="tv-row">
            <div className="tv-row-head"><h2 className="tv-heading court-slash">The bubble</h2><span className="tv-caption">Just inside and just outside the field</span></div>
            <div className="grid grid-cols-3 gap-3">{bubble.map(([label, teams]) => <div key={label} className="tv-panel tv-focusable tv-flat" tabIndex={0} data-focus-key={`bubble:${label}`}>
                <p className="mb-3 text-[13px] font-semibold text-[var(--tv-muted)]">{label}</p>
                <ul className="space-y-2.5">{teams.map((team) => <li key={team.team} className="flex items-center gap-2.5">
                    <Logo name={team.team} src={team.logo_url} size={24} /><span className="min-w-0 flex-1 truncate text-[14.5px] font-medium">{team.team}</span>
                    {team.seed ? <span className="text-[12.5px] tv-num text-[var(--tv-dim)]">{team.seed}</span> : null}
                </li>)}</ul>
            </div>)}</div>
        </section>}
    </>;
}

/** The projected tournament by host city: who plays there, and when. */
function Sites({ projection }) {
    const sites = tournamentSites(projection);
    if (!sites.length) return <Message title="No sites yet">Teams get their projected cities once the forecast can place the whole field.</Message>;
    return <div className="grid grid-cols-2 items-start gap-4">{sites.map((site) => <article key={site.city} className="tv-panel tv-focusable tv-flat !px-4 !py-3.5" tabIndex={0} data-focus-key={`site:${site.city}`}>
        <h2 className="court-display text-[26px] uppercase">{site.city}</h2>
        <p className="mt-1 truncate text-[13px] text-[var(--tv-muted)]">{site.venue}</p>
        {site.host && <p className="truncate text-[12px] text-[var(--tv-dim)]">Hosted by {site.host}</p>}
        {site.days.map((day) => <div key={day.date + day.round} className="mt-3 border-t border-[var(--tv-line)] pt-2">
            <p className="flex justify-between text-[12.5px] font-semibold"><span className="text-[var(--color-accent)]">{day.round}</span><span className="text-[var(--tv-muted)]">{formatShortDate(day.date)}</span></p>
            <ul className="mt-1.5 space-y-1">{day.games.map((game) => <li key={game.id} className="flex items-center gap-3 text-[14px]">
                {game.teams.map((team) => <span key={team.team} className="flex min-w-0 flex-1 items-center gap-1.5">
                    <span className="w-5 flex-none text-right text-[12px] tv-num text-[var(--tv-dim)]">{team.seed}</span><Logo name={team.team} src={team.logo_url} size={18} /><span className="truncate">{team.team}</span>
                </span>)}
            </li>)}</ul>
        </div>)}
    </article>)}</div>;
}

function Conferences({ projection }) {
    const [params, setParams] = useSearchParams();
    const all = projection.conference_tournaments || [];
    const leagues = conferenceOrder(all.map((item) => item.conference)).map((name) => all.find((item) => item.conference === name));
    const league = leagues.find((item) => item.conference === params.get("conference")) || leagues[0];
    if (!league) return <Message title="No conference tournaments yet" />;
    const choose = (name) => name !== league.conference && setParams((current) => { const next = new URLSearchParams(current); next.set("conference", name); return next; }, { replace: true });
    const champion = league.odds?.find((row) => row.team === league.champion);
    const best = league.odds?.[0]?.champion || 1;
    return <>
        {/* The row's own negative margin (room for the focus ring) would swallow a margin here: space it with a wrapper. */}
        <div className="mb-8"><div role="tablist" aria-label="Conference" className="tv-row-scroller">
            {leagues.map((item) => <button key={item.conference} type="button" role="tab" aria-selected={item.conference === league.conference}
                className="tv-chip tv-chip-short tv-focusable" data-focus-key={`fconf:${item.conference}`}
                onFocus={() => choose(item.conference)} onClick={() => choose(item.conference)}>{item.conference}</button>)}
        </div></div>
        <div className="grid grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] gap-4">
            <section className="tv-panel tv-focusable tv-flat" tabIndex={0} data-focus-key={`standings:${league.conference}`}>
                <div className="mb-2 flex items-baseline justify-between"><h2 className="tv-heading court-slash">Projected standings</h2><span className="tv-caption">Overall (conf.)</span></div>
                <ol>{(league.standings || []).slice(0, 12).map((row) => <li key={row.team} className={`flex items-center gap-3 border-t border-[var(--tv-line)] py-[6px] first:border-t-0 ${row.seed ? "" : "opacity-50"}`}>
                    <span className="w-5 text-right text-[12.5px] font-semibold tv-num text-[var(--tv-dim)]">{row.finish}</span>
                    <Logo name={row.team} src={row.logo_url} size={22} />
                    <span className="min-w-0 flex-1 truncate text-[14.5px] font-medium">{row.team}</span>
                    <span className="text-[13.5px] tv-num">{projectedRecord(row.record)} <span className="text-[var(--tv-dim)]">({projectedRecord(row.conference_record)})</span></span>
                </li>)}</ol>
            </section>
            <section className="tv-panel">
                <p className="tv-caption">{league.conference} tournament · {league.site}</p>
                {league.champion && <div className="mt-3 flex items-center gap-4">
                    <Logo name={league.champion} src={champion?.logo_url} size={56} plate />
                    <div className="min-w-0"><p className="text-[12.5px] font-semibold text-[var(--tv-muted)]">{league.champion_recorded ? "Champion" : "Projected champion"}</p><p className="truncate text-[20px] font-bold">{league.champion}</p></div>
                </div>}
                <h3 className="mt-5 mb-2 text-[13px] font-semibold text-[var(--tv-muted)]">Chance to win the tournament</h3>
                <ol className="space-y-2">{(league.odds || []).slice(0, 6).map((row) => <li key={row.team} className="flex items-center gap-2.5">
                    <Logo name={row.team} src={row.logo_url} size={20} />
                    <span className="w-[120px] truncate text-[13.5px] font-medium">{row.team}</span>
                    <span aria-hidden="true" className="h-[6px] flex-1 overflow-hidden rounded-full bg-[var(--tv-surface-2)]"><span className="block h-full rounded-full bg-[var(--color-accent)]" style={{ width: `${Math.max(3, (row.champion / best) * 100)}%` }} /></span>
                    <span className="w-11 text-right text-[13.5px] font-bold tv-num">{pct(row.champion)}</span>
                </li>)}</ol>
            </section>
        </div>
    </>;
}

export default function Forecast() {
    const [params, setParams] = useSearchParams();
    const tab = TABS.some(([key]) => key === params.get("tab")) ? params.get("tab") : "odds";
    const { data, loading, error, refresh } = useApi("/bracket/tournament");
    const projection = data?.projection;
    const choose = (key) => setParams(key === "odds" ? {} : { tab: key }, { replace: true });
    return <>
        <ScreenTitle title="Season Forecast" caption={projection?.through_date ? `The rest of the season played out · results through ${formatDate(projection.through_date)}` : "The rest of the season played out"} />
        <Tabs label="Forecast" value={tab} onChange={choose} options={TABS} className="mb-5" focusPrefix="forecast" />
        {loading && !data ? <div className="grid grid-cols-[300px_1fr] gap-4"><Skeleton height={330} /><Skeleton height={330} /></div>
            : error && !data ? <Message title="Couldn’t load the forecast" onRetry={refresh}>{error}</Message>
            : !projection ? <Message title="No forecast yet">{data?.projection_message}</Message>
            : tab === "bracket" ? <Bracket projection={projection} />
            : tab === "field" ? <Field projection={projection} />
            : tab === "sites" ? <Sites projection={projection} />
            : tab === "conferences" ? <Conferences projection={projection} />
            : <TitleOdds projection={projection} />}
    </>;
}
