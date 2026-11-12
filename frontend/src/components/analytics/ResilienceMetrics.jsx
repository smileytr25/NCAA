import { Link } from "react-router-dom";
import { Metric, StatGrid } from "../ui";
import { formatDate, formatNumber } from "../../lib/api";
import { percent, signed } from "../../lib/transition";

export default function ResilienceMetrics({ data }) {
    const maxMargin = Math.max(1, ...data.game_log.map((game) => Math.abs(game.margin)));
    const cards = [["Close games", data.close, "Final margin ≤ 5"], ["After a loss", data.bounce_back, "Next game after a loss"], ["Away", data.away, "Away-site results"], ["Neutral", data.neutral, "Neutral-site results"], ["AP underdog", data.ranked_underdog, "Opponent ranked higher"]];
    return <>
        <StatGrid className="grid-cols-2 lg:grid-cols-3">
            {cards.map(([label, record, detail]) => <Metric key={label} label={label} value={record.games ? `${record.wins}–${record.games - record.wins}` : "—"} detail={`${detail} · ${record.games} games${record.games ? ` · ${percent(record.win_pct)}` : ""}`} />)}
            <Metric label="Margin variability" value={formatNumber(data.margin_sd)} detail={`Std. deviation over ${data.games} games · lower is steadier`} />
        </StatGrid>
        <div className="card mt-4 p-5 sm:p-6">
            <div className="mb-5 flex flex-wrap justify-between gap-3 text-[13px] text-slate-400"><span>Average margin <span className="font-semibold tabular-nums text-slate-100">{signed(data.average_margin)}</span></span><span>20+ point wins <span className="font-semibold text-positive">{data.blowout_wins}</span> · losses <span className="font-semibold text-negative">{data.blowout_losses}</span></span></div>
            <div className="-mx-2 max-h-80 overflow-y-auto">{data.game_log.map((game) => <Link key={game.gameid} to={`/games/${encodeURIComponent(game.gameid)}`} className="grid grid-cols-[minmax(0,1fr)_100px_44px] items-center gap-3 rounded-lg px-2 py-1 text-[13px] transition-colors hover:bg-white/[0.04] sm:grid-cols-[minmax(0,1fr)_200px_48px]" title={`${formatDate(game.date)} · ${game.opponent} · margin ${signed(game.margin)}`}>
                <span className="truncate"><span className="tabular-nums text-slate-500">{formatDate(game.date)}</span> <span className="text-slate-300">{game.opponent}</span></span>
                <span className="relative flex h-6 items-center"><span className="absolute inset-y-0.5 left-1/2 w-px bg-white/15" /><span className={`absolute h-2.5 rounded-full ${game.margin > 0 ? "bg-positive/75" : "bg-negative/75"}`} style={{ left: game.margin > 0 ? "50%" : `${50 - Math.abs(game.margin) / maxMargin * 50}%`, width: `${Math.abs(game.margin) / maxMargin * 50}%` }} /></span>
                <span className={`text-right font-semibold tabular-nums ${game.margin > 0 ? "text-positive" : "text-negative"}`}>{signed(game.margin)}</span>
            </Link>)}</div>
        </div>
        <p className="mt-3 text-[12px] leading-5 text-slate-500">Close-game records describe final scores, not late-game possessions. These are separate signals with sample sizes shown, not a composite resilience rating. Venue splits depend on the stored location labels.</p>
    </>;
}
