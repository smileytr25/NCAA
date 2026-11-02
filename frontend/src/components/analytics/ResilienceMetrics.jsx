import { Link } from "react-router-dom";
import { Metric } from "../ui";
import { formatDate, formatNumber } from "../../lib/api";
import { percent, signed } from "../../lib/transition";

export default function ResilienceMetrics({ data }) {
    const maxMargin = Math.max(1, ...data.game_log.map((game) => Math.abs(game.margin)));
    const cards = [["Close games", data.close, "Final margin ≤ 5 points"], ["After a loss", data.bounce_back, "Next completed game after a loss"], ["Away", data.away, "Stored away-site results"], ["Neutral", data.neutral, "Stored neutral-site results"], ["AP underdog", data.ranked_underdog, "Opponent ranked higher in game-date AP poll"]];
    return <>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{cards.map(([label, record, detail]) => <Metric key={label} label={label} value={record.games ? `${record.wins}–${record.games - record.wins}` : "—"} detail={`${detail} · ${record.games} games${record.games ? ` · ${percent(record.win_pct)} wins` : ""}`} />)}<Metric label="Margin variability" value={formatNumber(data.margin_sd)} detail={`Population standard deviation · ${data.games} games; lower = more consistent margins`} /></div>
        <div className="mt-5 rounded-xl border border-white/10 bg-[#141c2a] p-5 sm:p-6"><div className="mb-5 flex flex-wrap justify-between gap-3 text-xs text-slate-400"><span>Average margin <span className="text-white">{signed(data.average_margin)}</span></span><span>20+ point wins <span className="text-emerald-300">{data.blowout_wins}</span> · losses <span className="text-rose-300">{data.blowout_losses}</span></span></div>
            <div className="max-h-80 space-y-2 overflow-y-auto pr-2">{data.game_log.map((game) => <Link key={game.gameid} to={`/games/${encodeURIComponent(game.gameid)}`} className="grid grid-cols-[minmax(0,1fr)_100px_40px] items-center gap-3 text-xs sm:grid-cols-[minmax(0,1fr)_180px_45px]" title={`${formatDate(game.date)} · ${game.opponent} · margin ${signed(game.margin)}`}><span className="truncate text-slate-400">{formatDate(game.date)} · {game.opponent}</span><span className="relative flex h-6 items-center"><span className="absolute inset-y-0 left-1/2 w-px bg-white/20" /><span className={`absolute h-2 rounded-sm ${game.margin > 0 ? "bg-emerald-400/70" : "bg-rose-400/70"}`} style={{ left: game.margin > 0 ? "50%" : `${50 - Math.abs(game.margin) / maxMargin * 50}%`, width: `${Math.abs(game.margin) / maxMargin * 50}%` }} /></span><span className={`text-right tabular-nums ${game.margin > 0 ? "text-emerald-300" : "text-rose-300"}`}>{signed(game.margin)}</span></Link>)}</div>
        </div>
        <p className="mt-3 text-xs leading-5 text-slate-500">Close-game records describe final scores, not late-game possessions. These are separate signals, with sample sizes shown; they are not a composite resilience rating. Venue splits depend on the stored location labels.</p>
    </>;
}
