import { useState } from "react";
import { PlayerPortrait } from "../ui";
import Segmented from "../ui/Segmented";
import { percent } from "../../lib/transition";
import { formatNumber } from "../../lib/api";

export default function ProductionConcentration({ data }) {
    const [stat, setStat] = useState("pts");
    const selected = data.find((row) => row.stat === stat);
    return <div className="card p-5 sm:p-7">
        <Segmented size="sm" label="Production category" value={stat} onChange={setStat} options={data.map((row) => [row.stat, row.label])} />
        <div className="mt-6 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">{[["Top player", percent(selected?.top_one)], ["Top three", percent(selected?.top_three)], ["Top five", percent(selected?.top_five)], ["Effective contributors", formatNumber(selected?.effective_contributors, 1)]].map(([label, value]) => <div key={label}><p className="stat-label">{label}</p><p className="stat-value">{value}</p></div>)}</div>
        <div key={stat} className="mt-7 max-h-[440px] space-y-3.5 overflow-y-auto pr-2">{selected?.players.map((player, i) => <div key={player.player} className="flex items-center gap-3">
            <span className="w-5 text-right text-[12px] tabular-nums text-slate-600">{i + 1}</span>
            <PlayerPortrait name={player.player} src={player.photo_url} size="h-8 w-8" />
            <div className="min-w-0 flex-1">
                <div className="mb-1.5 flex justify-between gap-3 text-[13px]"><span className="truncate text-slate-200">{player.player}</span><span className="font-semibold tabular-nums text-slate-100">{percent(player.share)}</span></div>
                <div className="meter"><span style={{ width: `${player.share}%`, animationDelay: `${Math.min(i, 10) * 35}ms` }} /></div>
            </div>
        </div>)}{!selected?.players.length && <p className="text-sm text-slate-500">No player production available.</p>}</div>
        <p className="mt-6 text-[12px] leading-5 text-slate-500">Shares use all stored player totals for this team. Effective contributors = 1 / sum of squared shares: five equal contributors gives 5; one player producing everything gives 1. Concentration describes dependence, not player quality.</p>
    </div>;
}
