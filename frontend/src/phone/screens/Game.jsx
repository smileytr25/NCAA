/**
 * One game on the phone: the scoreboard in the teams' colors, "Open on TV" while Courtside is open there, then
 * Overview (win probability or the forecast, and the facts), Box score (a team at a time), Plays, and Team stats.
 */
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { MatchupColors } from "../../context/TeamColorsContext";
import { formatDate, formatGameTime, formatNumber } from "../../lib/formatters";
import { lineScoreColumns, periodLabel, rotation, statusLine, teamStatRows } from "../../lib/gameCenter";
import { gamePhase, latestAwayChance, networks, statusText, tipoffAwayChance } from "../../tv/tvGames";
import WinChart from "../../tv/WinChart";
import { ChanceBar, Empty, Logo, OpenOnTv, Section, Segmented, Skeleton, TopBar } from "../ui";

const percent = (value) => `${Math.round(value * 100)}%`;

function Side({ name, logo, rank, record, dim }) {
    return <Link to={`/teams/${encodeURIComponent(name)}`} className={`flex min-w-0 flex-col items-center gap-2 text-center ${dim ? "opacity-55" : ""}`}>
        <Logo name={name} src={logo} size={60} plate />
        <span className="line-clamp-2 text-[15px] font-semibold leading-tight">{rank ? <span className="mr-1 text-[12px] opacity-70">{rank}</span> : null}{name}</span>
        {record && <span className="text-[12px] ph-num text-[var(--ph-muted)]">{record}</span>}
    </Link>;
}

function Fact({ label, children }) {
    if (!children) return null;
    return <div className="ph-row justify-between text-[14.5px]"><span className="text-[var(--ph-dim)]">{label}</span><span className="text-right font-medium">{children}</span></div>;
}

function Overview({ game, phase, series, prediction }) {
    // A finished game's line ends at 0 or 100%; show where it started instead.
    const chance = phase === "final" ? tipoffAwayChance(series) : latestAwayChance(series);
    const forecast = prediction?.prediction;
    const away = forecast?.[game.away_team], home = forecast?.[game.home_team];
    const started = phase !== "upcoming";
    const pregame = started ? series?.pregame : prediction?.metrics?.win_probability?.[game.away_team]?.p50;
    const favorite = pregame == null ? null : started ? (pregame >= 0.5 ? game.away_team : game.home_team) : prediction?.metrics?.favorite;
    const spread = started ? null : prediction?.metrics?.spread_estimate?.median;
    return <>
        {started && series?.points?.length > 1 ? <section className="ph-card p-4">
            <div className="flex items-baseline justify-between"><h2 className="ph-heading court-slash">Win probability</h2>{chance != null && <span className="text-[14px] font-semibold">{chance >= 0.5 ? game.away_team : game.home_team} {percent(Math.max(chance, 1 - chance))}{phase === "final" ? " at tipoff" : ""}</span>}</div>
            <div className="relative mt-3">
                <WinChart series={series} height={150} />
                <span className="absolute left-1 top-0 text-[11.5px] font-semibold text-[var(--ph-muted)]">{game.away_team} ↑</span>
                <span className="absolute bottom-0 left-1 text-[11.5px] font-semibold text-[var(--ph-muted)]">{game.home_team} ↓</span>
            </div>
        </section> : away && home ? <section className="ph-card p-4">
            <h2 className="ph-heading court-slash">Forecast</h2>
            <p className="court-display mt-3 text-center text-[58px]">{Math.round(away.median_pts)}<span className="mx-2 opacity-40">–</span>{Math.round(home.median_pts)}</p>
            {pregame != null && <div className="mt-3"><ChanceBar away={pregame} /><div className="mt-2 flex justify-between text-[13px] font-semibold ph-num"><span>{percent(pregame)}</span><span className="font-normal text-[var(--ph-dim)]">chance to win</span><span>{percent(1 - pregame)}</span></div></div>}
        </section> : null}
        <Section title="Game info">
            <div className="ph-list">
                <Fact label="Tip-off">{game.espn_scheduled_at ? `${formatDate(game.date)} · ${formatGameTime(game.espn_scheduled_at)}` : formatDate(game.date)}</Fact>
                <Fact label="Where">{game.venue_name ? `${game.venue_name}${game.neutral_site ? " (neutral)" : ""}` : null}</Fact>
                <Fact label="On">{networks(game)}</Fact>
                <Fact label="Favorite">{favorite ? `${favorite}${Number.isFinite(spread) ? ` by ${formatNumber(Math.abs(spread), 1)}` : ""}` : null}</Fact>
                <Fact label="Pregame odds">{pregame != null ? `${percent(pregame)} · ${percent(1 - pregame)}` : null}</Fact>
            </div>
        </Section>
    </>;
}

function boxRows(center, data, side, team) {
    const espn = center?.teams?.[side];
    if (espn?.players?.length) {
        const { starters, bench } = rotation(espn.players);
        return { starters, bench, totals: { pts: espn.score, reb: espn.stats?.reb, ast: espn.stats?.ast } };
    }
    const rows = (data?.players || []).filter((row) => row.team === team).map((row) => ({ name: row.player, short: row.player, min: formatNumber(row.mp, 0), pts: row.pts, reb: row.trb, ast: row.ast }));
    return { starters: rows.slice(0, 5), bench: rows.slice(5), totals: null };
}

function BoxScore({ game, center, data }) {
    const [side, setSide] = useState("away");
    const rows = boxRows(center, data, side, side === "away" ? game.away_team : game.home_team);
    const columns = [["min", "Min"], ["pts", "Pts"], ["reb", "Reb"], ["ast", "Ast"]];
    const group = (title, list) => list.length > 0 && <>
        <tr className="ph-group"><td colSpan={columns.length + 1}>{title}</td></tr>
        {list.map((row) => <tr key={row.id || row.name}><td className="max-w-[150px] truncate !text-[var(--ph-text)]">{row.short || row.name}</td>{columns.map(([key]) => <td key={key} className={key === "pts" ? "ph-strong" : ""}>{row[key] ?? "—"}</td>)}</tr>)}
    </>;
    return <>
        <Segmented label="Team" value={side} onChange={setSide} options={[["away", game.away_team], ["home", game.home_team]]} className="mb-3" />
        {!rows.starters.length ? <Empty title="No box score yet" /> : <div className="ph-list"><table className="ph-table">
            <thead><tr><th>Player</th>{columns.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead>
            <tbody>{group("Starters", rows.starters)}{group("Bench", rows.bench)}
                {rows.totals && <tr><td className="ph-strong">Team</td><td /><td className="ph-strong">{rows.totals.pts ?? "—"}</td><td>{rows.totals.reb ?? "—"}</td><td>{rows.totals.ast ?? "—"}</td></tr>}</tbody>
        </table></div>}
    </>;
}

function Plays({ game, center }) {
    const plays = (center?.plays || []).slice(0, 60);
    if (!plays.length) return <Empty title="No plays yet" />;
    const logos = { away: game.away_logo || center.teams?.away?.logo, home: game.home_logo || center.teams?.home?.logo };
    return <ol className="ph-list">{plays.map((play) => <li key={play.id} className={`flex items-start gap-3 px-4 py-2.5 ${play.scoring ? "" : "text-[var(--ph-muted)]"}`}>
        <span className="w-[58px] flex-none pt-[2px] text-[11.5px] leading-4 ph-num text-[var(--ph-dim)]">{play.clock}<br />{play.period ? periodLabel(play.period).replace(" half", "") : ""}</span>
        <span className="w-5 flex-none pt-[1px]">{play.side && <Logo name={play.side} src={logos[play.side]} size={18} />}</span>
        <span className={`min-w-0 flex-1 text-[14.5px] leading-5 ${play.scoring ? "font-semibold" : ""}`}>{play.text}</span>
        <span className={`flex-none text-[14px] ph-num ${play.scoring ? "font-bold" : ""}`}>{play.away}–{play.home}</span>
    </li>)}</ol>;
}

function TeamStats({ center }) {
    const rows = teamStatRows(center?.teams);
    if (!rows.length) return <Empty title="No team stats yet" />;
    return <div className="ph-card space-y-4 p-4">
        <div className="flex justify-between text-[13px] font-semibold"><span>{center.teams.away.abbreviation}</span><span>{center.teams.home.abbreviation}</span></div>
        {rows.map((row) => <div key={row.key}>
            <div className="flex items-baseline justify-between gap-2 text-[14px] ph-num">
                <span className={row.leader === "away" ? "font-bold" : "text-[var(--ph-muted)]"}>{row.awayText}</span>
                <span className="text-[12px] text-[var(--ph-dim)]">{row.label}</span>
                <span className={row.leader === "home" ? "font-bold" : "text-[var(--ph-muted)]"}>{row.homeText}</span>
            </div>
            <div className="mt-1.5 flex h-[5px] gap-[3px]">
                <span className="rounded-l-full" style={{ flexGrow: row.awayShare, background: "var(--viz-away)", opacity: row.leader === "home" ? 0.45 : 1 }} />
                <span className="rounded-r-full" style={{ flexGrow: 1 - row.awayShare, background: "var(--viz-home)", opacity: row.leader === "away" ? 0.45 : 1 }} />
            </div>
        </div>)}
    </div>;
}

function LineScore({ teams }) {
    if (!teams?.away?.linescores?.length) return null;
    const columns = lineScoreColumns(teams);
    return <table className="mx-auto mt-3 text-[12.5px] ph-num"><thead><tr className="text-[10.5px] text-[var(--ph-dim)]"><th />{columns.map((name) => <th key={name} className="w-9 font-semibold">{name}</th>)}<th className="w-9 font-semibold">T</th></tr></thead>
        <tbody>{["away", "home"].map((side) => <tr key={side} className="text-[var(--ph-muted)]"><th className="pr-2 text-left font-semibold text-[var(--ph-text)]">{teams[side].abbreviation}</th>{columns.map((name, i) => <td key={name} className="text-center">{teams[side].linescores[i] ?? "–"}</td>)}<td className="text-center font-bold text-[var(--ph-text)]">{teams[side].score ?? "–"}</td></tr>)}</tbody></table>;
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
    const [tab, setTab] = useState("overview");
    const center = espn?.center;

    if (loading && !game) return <><TopBar /><Skeleton height={240} /><Skeleton height={200} className="mt-4" /></>;
    if (!game) return <><TopBar /><Empty title="Couldn’t load this game" onRetry={refresh}>{error}</Empty></>;

    const away = center?.teams?.away, home = center?.teams?.home;
    const shownPhase = center ? (center.live && !center.status?.completed ? "live" : center.status?.completed ? "final" : phase) : phase;
    const awayPoints = away?.score ?? game.away_points, homePoints = home?.score ?? game.home_points;
    const awayWon = shownPhase === "final" && Number(awayPoints) > Number(homePoints);
    const homeWon = shownPhase === "final" && Number(homePoints) > Number(awayPoints);
    const tabs = [["overview", "Overview"], ...(shownPhase !== "upcoming" ? [["box", "Box"]] : []), ...(center ? [["plays", "Plays"], ["stats", "Stats"]] : [])];
    const status = center ? statusLine(center.status) : statusText(game);

    return <MatchupColors a={game.away_team} b={game.home_team} className="block"
        fallback={{ [game.away_team]: away && { primary: away.color, secondary: away.alternate_color }, [game.home_team]: home && { primary: home.color, secondary: home.alternate_color } }}>
        <TopBar label="Back" />
        <section className="ph-hero court-matchup">
            <div className="grid grid-cols-[1fr_auto_1fr] items-start gap-2">
                <Side name={game.away_team} logo={game.away_logo} rank={game.away_rank} record={away?.record} dim={homeWon} />
                <div className="flex min-w-[118px] flex-col items-center pt-3 text-center">
                    {(shownPhase !== "upcoming" || game.espn_scheduled_at) && <p className={`text-[12.5px] font-semibold ${shownPhase === "live" ? "ph-live" : "text-[var(--ph-muted)]"}`}>{shownPhase === "live" && <span aria-hidden="true" className="ph-live-dot" />}{shownPhase === "upcoming" ? formatDate(game.date) : status}</p>}
                    {shownPhase === "upcoming"
                        ? <p className="court-display mt-1.5 text-[38px]">{game.espn_scheduled_at ? formatGameTime(game.espn_scheduled_at).replace(/ [A-Z]{3}$/, "") : formatDate(game.date)}</p>
                        : <p className="ph-hero-score court-display mt-1"><span className={homeWon ? "opacity-50" : ""}>{awayPoints}</span><span className="mx-1 opacity-40">–</span><span className={awayWon ? "opacity-50" : ""}>{homePoints}</span></p>}
                    {shownPhase === "upcoming" && networks(game) && <p className="mt-1 text-[12.5px] text-[var(--ph-muted)]">{networks(game)}</p>}
                </div>
                <Side name={game.home_team} logo={game.home_logo} rank={game.home_rank} record={home?.record} dim={awayWon} />
            </div>
            <LineScore teams={center?.teams} />
        </section>
        <div className="mt-3 flex justify-center empty:hidden"><OpenOnTv path={`/games/${encodeURIComponent(gameid)}`} /></div>
        {tabs.length > 1 && <Segmented label="Game" value={tab} onChange={setTab} options={tabs} className="my-4" />}
        <div className={tabs.length > 1 ? "" : "mt-4"}>
            {tab === "overview" && <Overview game={game} phase={shownPhase} series={wp?.series} prediction={prediction} />}
            {tab === "box" && <BoxScore game={game} center={center} data={data} />}
            {tab === "plays" && <Plays game={game} center={center} />}
            {tab === "stats" && <TeamStats center={center} />}
        </div>
    </MatchupColors>;
}
