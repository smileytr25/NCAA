import { Link, useParams, useSearchParams } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, Metric, PageShell, PlayerPortrait, SectionHeading } from "../components/ui";

function PlayerDetail() {
    const { player } = useParams();
    const [params] = useSearchParams();
    const { data, loading, error } = useApi(`/players/${encodeURIComponent(player)}`, { team: params.get("team") || "" });
    const profile = data?.player;
    const rankDetail = (key) => {
        const rank = data?.ranks?.[key];
        return rank ? `#${rank.team} team · #${rank.conference} conference · #${rank.national} national` : key.includes("pct") ? "Minimum attempts required for rank" : "Ranks require 3 games";
    };
    return <PageShell>
        <Link to="/players" className="text-sm text-[#e4ba73]">← All players</Link>
        <DataState loading={loading} error={error}>
            {profile && <>
                <div className="mt-7 flex flex-col items-start gap-5 border-b sm:flex-row sm:items-center border-white/10 pb-8"><PlayerPortrait name={profile.player} src={profile.photo_url} size="h-24 w-24" /><div><p className="text-xs font-semibold uppercase tracking-widest text-[#e4ba73]">{profile.conference || "College basketball"}</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-white sm:text-4xl">{profile.player}</h1><Link to={`/teams/${encodeURIComponent(profile.team)}`} className="mt-2 inline-block text-sm text-slate-400 hover:text-white">{profile.team} →</Link></div></div>
                <section className="mt-9"><SectionHeading title="Season production" caption={`${profile.gp} games · ${profile.gs} starts · per game averages and ranks among qualified players`} /><div className="grid grid-cols-2 gap-3 md:grid-cols-4"><Metric label="Points" value={formatNumber(profile.pts)} detail={rankDetail("pts")} /><Metric label="Rebounds" value={formatNumber(profile.trb)} detail={rankDetail("trb")} /><Metric label="Assists" value={formatNumber(profile.ast)} detail={rankDetail("ast")} /><Metric label="Steals" value={formatNumber(profile.stl)} detail={rankDetail("stl")} /><Metric label="Blocks" value={formatNumber(profile.blk)} detail={rankDetail("blk")} /><Metric label="Minutes" value={formatNumber(profile.minutes)} detail={rankDetail("mp")} /><Metric label="FG%" value={profile.fg_pct == null ? "—" : `${formatNumber(Number(profile.fg_pct) * 100)}%`} detail={rankDetail("fg_pct")} /><Metric label="3P%" value={profile.fg3_pct == null ? "—" : `${formatNumber(Number(profile.fg3_pct) * 100)}%`} detail={rankDetail("fg3_pct")} /></div></section>
                <section className="mt-12"><SectionHeading title="Recent game log" /><div className="overflow-x-auto rounded-xl border border-white/10"><table className="w-full min-w-[740px] text-left text-sm"><thead className="bg-white/5 text-xs uppercase tracking-wider text-slate-500"><tr><th className="px-4 py-3">Date</th><th className="px-4 py-3">Opponent</th><th className="px-4 py-3">Result</th><th className="px-4 py-3 text-right">MIN</th><th className="px-4 py-3 text-right">PTS</th><th className="px-4 py-3 text-right">REB</th><th className="px-4 py-3 text-right">AST</th><th className="px-4 py-3 text-right">3PM</th></tr></thead><tbody>{data.games.map((game) => <tr key={game.gameid} className="border-t border-white/5"><td className="px-4 py-3"><Link to={`/games/${encodeURIComponent(game.gameid)}`} className="text-[#e4ba73] hover:underline">{formatDate(game.date)}</Link></td><td className="px-4 py-3">{game.opponent}</td><td className="px-4 py-3 text-slate-400">{game.result}</td><td className="px-4 py-3 text-right tabular-nums">{formatNumber(game.mp, 0)}</td><td className="px-4 py-3 text-right tabular-nums">{game.pts ?? "—"}</td><td className="px-4 py-3 text-right tabular-nums">{game.trb ?? "—"}</td><td className="px-4 py-3 text-right tabular-nums">{game.ast ?? "—"}</td><td className="px-4 py-3 text-right tabular-nums">{game.fg3m ?? "—"}</td></tr>)}</tbody></table></div></section>
            </>}
        </DataState>
    </PageShell>;
}

export default PlayerDetail;
