/**
 * One game on the TV: a team-colored scoreboard with ways to watch, then tabs that each fit the screen —
 * Overview (win probability or the forecast, and the game's facts), Box score (both teams side by side),
 * Plays (newest first), and Team stats.
 */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { Play, X } from "lucide-react";
import { useApi } from "../../hooks/useApi";
import { MatchupColors } from "../../context/TeamColorsContext";
import { formatDate, formatGameTime, formatNumber } from "../../lib/formatters";
import { lineScoreColumns, periodLabel, rotation, statusLine, teamStatRows } from "../../lib/gameCenter";
import { gamePhase, latestAwayChance, networks, statusText, tipoffAwayChance } from "../tvGames";
import { useWatch } from "../useWatch";
import { ChanceBar, LiveDot, Logo, MacPrompt, Message, Skeleton, Tabs, TvButton } from "../ui";
import WinChart from "../WinChart";

const percent = (value) => `${Math.round(value * 100)}%`;

/** "Sunday, Nov 29" for a game that hasn't started (the time itself is the big number below). */
function tipDay(game) {
    const date = new Date(`${String(game.date).slice(0, 10)}T12:00:00Z`);
    return Number.isFinite(date.getTime()) ? new Intl.DateTimeFormat("en-US", { weekday: "long", month: "short", day: "numeric", timeZone: "UTC" }).format(date) : formatDate(game.date);
}

function Side({ name, logo, rank, record, dim }) {
    return <div className={`tv-hero-team ${dim ? "opacity-60" : ""}`}>
        <Logo name={name} src={logo} size={76} plate />
        <span className="tv-name">{rank ? <span className="mr-1.5 text-[14px] font-semibold opacity-70">{rank}</span> : null}{name}</span>
        {record && <span className="text-[13px] tv-num text-[var(--tv-muted)]">{record}</span>}
    </div>;
}

function LineScore({ teams }) {
    if (!teams?.away?.linescores?.length) return null;
    const columns = lineScoreColumns(teams);
    return <table className="mt-3 text-[13px] tv-num" aria-label="Score by half">
        <thead><tr className="text-[11px] text-[var(--tv-dim)]"><th />{columns.map((name) => <th key={name} className="w-10 font-semibold">{name}</th>)}<th className="w-10 font-semibold">T</th></tr></thead>
        <tbody>{["away", "home"].map((side) => <tr key={side} className="text-[var(--tv-muted)]">
            <th className="pr-3 text-left font-semibold text-[var(--tv-text)]">{teams[side].abbreviation}</th>
            {columns.map((name, i) => <td key={name} className="text-center">{teams[side].linescores[i] ?? "–"}</td>)}
            <td className="text-center font-bold text-[var(--tv-text)]">{teams[side].score ?? "–"}</td>
        </tr>)}</tbody>
    </table>;
}

function Fact({ label, children }) {
    if (!children) return null;
    return <div className="flex justify-between gap-4 border-t border-[var(--tv-line)] py-2.5 text-[14.5px]">
        <span className="text-[var(--tv-dim)]">{label}</span><span className="text-right font-medium">{children}</span>
    </div>;
}

/** The swing that moved the line most: "Smith 3-pointer (Furman 41% → 63%)", told from the side it helped. */
function biggestSwing(series, game) {
    const points = series?.points || [];
    const index = (series?.swings || []).find((i) => points[i] && points[i - 1]);
    if (index === undefined) return null;
    const before = points[index - 1].p, after = points[index].p;
    const [team, from, to] = after >= before ? [game.away_team, before, after] : [game.home_team, 1 - before, 1 - after];
    return `${points[index].text} (${team} ${percent(from)} → ${percent(to)})`;
}

function Overview({ game, phase, series, prediction }) {
    // A finished game's line ends at 0 or 100%; show where it started instead.
    const chance = phase === "final" ? tipoffAwayChance(series) : latestAwayChance(series);
    const forecast = prediction?.prediction;
    const metrics = prediction?.metrics;
    const awayForecast = forecast?.[game.away_team], homeForecast = forecast?.[game.home_team];
    const started = phase !== "upcoming";
    // Once a game starts the forecast's metrics follow the score; the win-probability line keeps the pregame number.
    const pregame = started ? series?.pregame : metrics?.win_probability?.[game.away_team]?.p50;
    const favorite = pregame == null ? null : started ? (pregame >= 0.5 ? game.away_team : game.home_team) : metrics?.favorite;
    const spread = started ? null : metrics?.spread_estimate?.median;
    const swing = biggestSwing(series, game);
    return <div className="grid grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)] gap-4">
        <div className="tv-panel tv-focusable tv-flat" tabIndex={0} data-focus-key="panel:overview">
            {phase !== "upcoming" && series?.points?.length > 1 ? <>
                <div className="mb-3 flex items-baseline justify-between">
                    <h2 className="tv-heading court-slash">Win probability</h2>
                    {chance != null && <span className="text-[15px] font-semibold">{chance >= 0.5 ? game.away_team : game.home_team} {percent(Math.max(chance, 1 - chance))}{phase === "live" ? " now" : phase === "final" ? " at tipoff" : ""}</span>}
                </div>
                <div className="relative">
                    <WinChart series={series} />
                    <span className="absolute left-2 top-1 text-[12px] font-semibold text-[var(--tv-muted)]">{game.away_team} ↑</span>
                    <span className="absolute bottom-1 left-2 text-[12px] font-semibold text-[var(--tv-muted)]">{game.home_team} ↓</span>
                </div>
                {swing && <p className="mt-3 truncate text-[13.5px] text-[var(--tv-muted)]"><span className="font-semibold text-[var(--tv-text)]">Biggest swing:</span> {swing}</p>}
            </> : awayForecast && homeForecast ? <>
                <h2 className="tv-heading court-slash">Forecast</h2>
                <div className="mt-5 grid grid-cols-[1fr_auto_1fr] items-center gap-4 text-center">
                    <div><Logo name={game.away_team} src={game.away_logo} size={44} /><p className="mt-2 text-[14px] text-[var(--tv-muted)]">{game.away_team}</p></div>
                    <p className="court-display text-[72px]">{Math.round(awayForecast.median_pts)}<span className="mx-3 opacity-40">–</span>{Math.round(homeForecast.median_pts)}</p>
                    <div><Logo name={game.home_team} src={game.home_logo} size={44} /><p className="mt-2 text-[14px] text-[var(--tv-muted)]">{game.home_team}</p></div>
                </div>
                {pregame != null && <div className="mt-6"><ChanceBar away={pregame} /><div className="mt-2 flex justify-between text-[14px] font-semibold tv-num"><span>{percent(pregame)}</span><span className="font-normal text-[var(--tv-dim)]">chance to win</span><span>{percent(1 - pregame)}</span></div></div>}
            </> : <Message title="No forecast yet">The model forecasts a game once both teams have played enough.</Message>}
        </div>
        <div className="tv-panel">
            <h2 className="tv-heading court-slash mb-2">Game info</h2>
            <Fact label="Tip-off">{game.espn_scheduled_at ? `${formatDate(game.date)} · ${formatGameTime(game.espn_scheduled_at)}` : formatDate(game.date)}</Fact>
            <Fact label="Where">{game.venue_name ? `${game.venue_name}${game.neutral_site ? " (neutral)" : ""}` : null}</Fact>
            <Fact label="On">{networks(game)}</Fact>
            <Fact label="Records">{game.away_record && game.home_record ? `${game.away_record.wins}–${game.away_record.losses} · ${game.home_record.wins}–${game.home_record.losses}` : null}</Fact>
            <Fact label="Favorite">{favorite ? `${favorite}${Number.isFinite(spread) ? ` by ${formatNumber(Math.abs(spread), 1)}` : ""}` : null}</Fact>
            <Fact label="Pregame odds">{pregame != null ? `${game.away_team} ${percent(pregame)} · ${game.home_team} ${percent(1 - pregame)}` : null}</Fact>
            {prediction?.actual?.upset && <p className="mt-3 text-[14px] font-semibold text-[var(--color-accent)]">Upset: {prediction.actual.winner} beat the forecast.</p>}
        </div>
    </div>;
}

/** ESPN's box rows, or the nightly Sports Reference box mapped to the same shape. */
function boxRows(center, data, side, team) {
    const espn = center?.teams?.[side];
    if (espn?.players?.length) {
        const { starters, bench } = rotation(espn.players);
        return { starters, bench, totals: { pts: espn.score, reb: espn.stats?.reb, ast: espn.stats?.ast, fg: espn.stats?.fg } };
    }
    const rows = (data?.players || []).filter((row) => row.team === team).map((row) => ({
        name: row.player, short: row.player, min: formatNumber(row.mp, 0), pts: row.pts, reb: row.trb, ast: row.ast, fg: `${row.fgm}-${row.fga}`,
    }));
    return { starters: rows.slice(0, 5), bench: rows.slice(5), totals: null };
}

function BoxTeam({ name, logo, rows }) {
    const columns = [["min", "Min"], ["pts", "Pts"], ["reb", "Reb"], ["ast", "Ast"], ["fg", "FG"]];
    const group = (title, list) => list.length > 0 && <>
        <tr className="tv-group"><td colSpan={columns.length + 1}>{title}</td></tr>
        {list.map((row) => <tr key={row.id || row.name}>
            <td className="max-w-[150px] truncate !text-[var(--tv-text)]">{row.short || row.name}</td>
            {columns.map(([key]) => <td key={key} className={key === "pts" ? "tv-strong" : ""}>{row[key] ?? "—"}</td>)}
        </tr>)}
    </>;
    return <div className="min-w-0">
        <div className="mb-2 flex items-center gap-3"><Logo name={name} src={logo} size={28} /><h2 className="tv-heading truncate">{name}</h2></div>
        <table className="tv-table">
            <thead><tr><th>Player</th>{columns.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead>
            <tbody>
                {group("Starters", rows.starters)}
                {group("Bench", rows.bench)}
                {rows.totals && <tr><td className="tv-strong">Team</td><td /><td className="tv-strong">{rows.totals.pts ?? "—"}</td><td>{rows.totals.reb ?? "—"}</td><td>{rows.totals.ast ?? "—"}</td><td>{rows.totals.fg ?? "—"}</td></tr>}
            </tbody>
        </table>
    </div>;
}

function BoxScore({ game, center, data }) {
    const away = boxRows(center, data, "away", game.away_team), home = boxRows(center, data, "home", game.home_team);
    if (!away.starters.length && !home.starters.length) return <Message title="No box score yet">It fills in once the game tips off.</Message>;
    return <div className="tv-panel tv-focusable tv-flat grid grid-cols-2 gap-8" tabIndex={0} data-focus-key="panel:box">
        <BoxTeam name={game.away_team} logo={game.away_logo} rows={away} />
        <BoxTeam name={game.home_team} logo={game.home_logo} rows={home} />
    </div>;
}

function Plays({ game, center }) {
    const plays = (center?.plays || []).slice(0, 40);  // ESPN's feed is newest first.
    if (!plays.length) return <Message title="No plays yet">Plays appear here as the game goes.</Message>;
    const logos = { away: game.away_logo || center.teams?.away?.logo, home: game.home_logo || center.teams?.home?.logo };
    return <div className="tv-panel tv-focusable tv-flat" tabIndex={0} data-focus-key="panel:plays">
        <ol>{plays.map((play) => <li key={play.id} className={`flex items-center gap-4 border-t border-[var(--tv-line)] py-2.5 first:border-t-0 ${play.scoring ? "" : "text-[var(--tv-muted)]"}`}>
            <span className="w-[92px] flex-none text-[12.5px] tv-num text-[var(--tv-dim)]">{play.clock} · {play.period ? periodLabel(play.period).replace(" half", "") : ""}</span>
            <span className="w-7 flex-none">{play.side && <Logo name={play.side} src={logos[play.side]} size={24} />}</span>
            <span className={`min-w-0 flex-1 text-[15px] ${play.scoring ? "font-semibold" : ""}`}>{play.text}</span>
            <span className={`flex-none text-[15px] tv-num ${play.scoring ? "font-bold" : ""}`}>{play.away}–{play.home}</span>
        </li>)}</ol>
    </div>;
}

function TeamStats({ center }) {
    const rows = teamStatRows(center?.teams);
    if (!rows.length) return <Message title="No team stats yet">They appear once the game tips off.</Message>;
    const { away, home } = center.teams;
    return <div className="tv-panel tv-focusable tv-flat" tabIndex={0} data-focus-key="panel:stats">
        <div className="mb-3 flex justify-between text-[15px] font-semibold"><span>{away.name}</span><span>{home.name}</span></div>
        <ul className="grid grid-cols-2 gap-x-10 gap-y-4">{rows.map((row) => <li key={row.key}>
            <div className="flex items-baseline justify-between gap-2 text-[14px] tv-num">
                <span className={row.leader === "away" ? "font-bold" : "text-[var(--tv-muted)]"}>{row.awayText}</span>
                <span className="text-[12.5px] text-[var(--tv-dim)]">{row.label}</span>
                <span className={row.leader === "home" ? "font-bold" : "text-[var(--tv-muted)]"}>{row.homeText}</span>
            </div>
            <div className="mt-1.5 flex h-[6px] gap-[3px]">
                <span className="rounded-l-full" style={{ flexGrow: row.awayShare, background: "var(--viz-away)", opacity: row.leader === "home" ? 0.45 : 1 }} />
                <span className="rounded-r-full" style={{ flexGrow: 1 - row.awayShare, background: "var(--viz-home)", opacity: row.leader === "away" ? 0.45 : 1 }} />
            </div>
        </li>)}</ul>
    </div>;
}

export default function Game() {
    const { gameid } = useParams();
    const id = encodeURIComponent(gameid);
    const { data, loading, error, refresh } = useApi(`/games/${id}`);
    const game = data?.game;
    const phase = gamePhase(game);
    const { data: prediction, loading: predictionLoading } = useApi(game ? `/games/${id}/prediction` : null);
    const { data: espn } = useApi(game && phase !== "upcoming" ? `/games/${id}/live` : null, {}, { refreshInterval: phase === "live" ? 15000 : 0 });
    const { data: wp } = useApi(game && phase !== "upcoming" && !predictionLoading ? `/games/${id}/win-probability` : null, {}, { refreshInterval: phase === "live" ? 15000 : 0 });
    const nowPhase = espn?.center ? (espn.center.live && !espn.center.status?.completed ? "live" : espn.center.status?.completed ? "final" : phase) : phase;
    const { canWatch, busy, pivotShowing, watch, hidePivot, note, prompt, cancel } = useWatch(game, nowPhase);
    const [tab, setTab] = useState("overview");
    const center = espn?.center;

    if (loading && !game) return <><Skeleton height={250} /><Skeleton height={220} className="mt-5" /></>;
    if (!game) return <Message title="Couldn’t load this game" onRetry={refresh}>{error || "It may have moved."}</Message>;

    const away = center?.teams?.away, home = center?.teams?.home;
    const awayPoints = away?.score ?? game.away_points, homePoints = home?.score ?? game.home_points;
    const nowLive = center ? center.live && !center.status?.completed : phase === "live";
    const shownPhase = nowPhase;
    const status = center ? statusLine(center.status) : statusText(game);
    const hasCenter = Boolean(center);
    const tabs = [["overview", "Overview"], ...(shownPhase !== "upcoming" ? [["box", "Box score"]] : []), ...(hasCenter ? [["plays", "Plays"], ["stats", "Team stats"]] : [])];
    const awayWon = shownPhase === "final" && Number(awayPoints) > Number(homePoints);
    const homeWon = shownPhase === "final" && Number(homePoints) > Number(awayPoints);

    return <MatchupColors a={game.away_team} b={game.home_team} className="block"
        fallback={{ [game.away_team]: away && { primary: away.color, secondary: away.alternate_color }, [game.home_team]: home && { primary: home.color, secondary: home.alternate_color } }}>
        <section className="tv-hero court-matchup px-10 pb-6 pt-6">
            <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-6">
                <Side name={game.away_team} logo={game.away_logo} rank={game.away_rank} record={away?.record} dim={homeWon} />
                <div className="flex min-w-[240px] flex-col items-center text-center">
                    {/* Before tip-off: the day on top and the time big; without a listed time, the day takes the big line. */}
                    {(shownPhase !== "upcoming" || game.espn_scheduled_at) && <p className={`flex items-center gap-2 text-[14px] font-semibold ${shownPhase === "live" ? "text-[var(--tv-live)]" : "text-[var(--tv-muted)]"}`}>{shownPhase === "live" && <LiveDot />}{shownPhase === "upcoming" ? tipDay(game) : status}</p>}
                    {shownPhase === "upcoming"
                        ? <p className="court-display mt-2 text-[60px]">{game.espn_scheduled_at ? formatGameTime(game.espn_scheduled_at).replace(/ [A-Z]{3}$/, "") : tipDay(game)}</p>
                        : <p className="tv-hero-score court-display mt-2" aria-live={nowLive ? "polite" : undefined}>
                            <span className={homeWon ? "opacity-50" : ""}>{awayPoints}</span><span className="mx-3 opacity-40">–</span><span className={awayWon ? "opacity-50" : ""}>{homePoints}</span>
                        </p>}
                    <LineScore teams={center?.teams} />
                    {shownPhase === "upcoming" && networks(game) && <p className="mt-1 text-[14px] text-[var(--tv-muted)]">{networks(game)}</p>}
                </div>
                <Side name={game.home_team} logo={game.home_logo} rank={game.home_rank} record={home?.record} dim={awayWon} />
            </div>
            {(canWatch || pivotShowing) && <div className="mt-5 flex justify-center gap-3">
                {canWatch && <TvButton primary autoFocus focusKey="watch" onClick={watch} disabled={busy}>
                    <Play aria-hidden="true" size={17} fill="currentColor" />{shownPhase === "final" ? "Replay from the start" : "Watch live"} with Pivot
                </TvButton>}
                {pivotShowing && <TvButton focusKey="hide-pivot" onClick={hidePivot}><X aria-hidden="true" size={17} />Hide Pivot</TvButton>}
            </div>}
        </section>
        {tabs.length > 1 ? <Tabs label="Game" value={tab} onChange={setTab} options={tabs} className="mb-4 mt-5" focusPrefix="game-tab" /> : <div className="h-5" />}
        {tab === "overview" && <Overview game={game} phase={shownPhase} series={wp?.series} prediction={prediction} />}
        {tab === "box" && <BoxScore game={game} center={center} data={data} />}
        {tab === "plays" && <Plays game={game} center={center} />}
        {tab === "stats" && <TeamStats center={center} />}
        {note && <div role="status" className="tv-toast">{note}</div>}
        <MacPrompt prompt={prompt} onCancel={cancel} />
    </MatchupColors>;
}
