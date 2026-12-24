import { DetailBack, DetailLink } from "../components/DetailNavigation";
import FormChart from "../components/FormChart";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, Metric, PageShell, PlayerPortrait, SectionHeading, SkeletonRows, StatGrid } from "../components/ui";
import EntityHeader from "../components/ui/EntityHeader";

function PlayerDetail() {
    const { player } = useParams();
    const [params] = useSearchParams();
    const { data, loading, error } = useApi(`/players/${encodeURIComponent(player)}`, { team: params.get("team") || "" });
    const profile = data?.player;
    const rankDetail = (key) => {
        const rank = data?.ranks?.[key];
        return rank ? `#${rank.team} on team · #${rank.conference} conf · #${rank.national} D-I` : key.includes("pct") ? "Minimum attempts required" : "Rank after 3 games";
    };
    const pct = (value) => value == null ? "—" : `${formatNumber(Number(value) * 100)}%`;
    return <PageShell>
        <DetailBack to="/players">Players</DetailBack>
        <DataState loading={loading} error={error} skeleton={<div className="mt-6"><SkeletonRows rows={6} /></div>}>
            {profile && <>
                <EntityHeader
                    media={<PlayerPortrait name={profile.player} src={profile.photo_url} size="h-20 w-20 sm:h-24 sm:w-24" />}
                    eyebrow={profile.conference || "College basketball"}
                    title={profile.player}
                    meta={<><Link to={`/teams/${encodeURIComponent(profile.team)}`} className="link">{profile.team}</Link><span className="tabular-nums">{profile.gp} games · {profile.gs} starts</span></>}
                />
                <section className="mt-10">
                    <SectionHeading title="Season production" caption="Per-game averages and ranks among qualified players" />
                    <StatGrid>
                        <Metric label="Points" value={formatNumber(profile.pts)} detail={rankDetail("pts")} />
                        <Metric label="Rebounds" value={formatNumber(profile.trb)} detail={rankDetail("trb")} />
                        <Metric label="Assists" value={formatNumber(profile.ast)} detail={rankDetail("ast")} />
                        <Metric label="Minutes" value={formatNumber(profile.minutes)} detail={rankDetail("mp")} />
                        <Metric label="Steals" value={formatNumber(profile.stl)} detail={rankDetail("stl")} />
                        <Metric label="Blocks" value={formatNumber(profile.blk)} detail={rankDetail("blk")} />
                        <Metric label="Field goal %" value={pct(profile.fg_pct)} detail={rankDetail("fg_pct")} />
                        <Metric label="Three-point %" value={pct(profile.fg3_pct)} detail={rankDetail("fg3_pct")} />
                    </StatGrid>
                    <FormChart games={data.games}/>
                </section>
                <section className="mt-14">
                    <SectionHeading title="Game log" />
                    <div className="table-wrap"><table className="data-table min-w-[720px]">
                        <thead><tr><th>Date</th><th>Opponent</th><th>Result</th><th className="num">MIN</th><th className="num">PTS</th><th className="num">REB</th><th className="num">AST</th><th className="num">FG</th><th className="num">3PT</th></tr></thead>
                        <tbody>{data.games.map((game) => <tr key={game.gameid}>
                            <td><DetailLink to={`/games/${encodeURIComponent(game.gameid)}`} className="link whitespace-nowrap">{formatDate(game.date)}</DetailLink></td>
                            <td><Link to={`/teams/${encodeURIComponent(game.opponent)}`} className="font-medium text-slate-100 transition-colors hover:text-accent">{game.opponent}</Link></td>
                            <td className={`font-semibold ${game.result === "W" ? "text-positive" : game.result === "L" ? "text-negative" : "muted"}`}>{game.result}</td>
                            <td className="num muted">{formatNumber(game.mp, 0)}</td>
                            <td className="num strong">{game.pts ?? "—"}</td>
                            <td className="num">{game.trb ?? "—"}</td>
                            <td className="num">{game.ast ?? "—"}</td>
                            <td className="num">{game.fga != null ? `${game.fgm}–${game.fga}` : "—"}</td>
                            <td className="num">{game.fg3a != null ? `${game.fg3m}–${game.fg3a}` : "—"}</td>
                        </tr>)}</tbody>
                    </table></div>
                </section>
            </>}
        </DataState>
    </PageShell>;
}

export default PlayerDetail;
