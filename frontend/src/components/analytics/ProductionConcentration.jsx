import { useState } from "react";
import { PlayerPortrait } from "../ui";
import { percent } from "../../lib/transition";
import { formatNumber } from "../../lib/api";

export default function ProductionConcentration({ data }) {
    const [stat, setStat] = useState("pts");
    const selected = data.find((row) => row.stat === stat);
    return <div className="rounded-xl border border-white/10 bg-[#141c2a] p-5 sm:p-6">
        <div role="group" aria-label="Production category" className="mb-6 flex flex-wrap gap-2">{data.map((row) => <button key={row.stat} onClick={() => setStat(row.stat)} aria-pressed={stat === row.stat} className={`rounded-lg border px-3 py-2 text-xs transition-colors ${stat === row.stat ? "border-[#e4ba73]/40 bg-[#e4ba73]/10 text-[#e4ba73]" : "border-white/10 text-slate-400 hover:text-white"}`}>{row.label}</button>)}</div>
        <div className="mb-6 grid grid-cols-2 gap-5 sm:grid-cols-4">{[["Top player", percent(selected?.top_one)], ["Top three", percent(selected?.top_three)], ["Top five", percent(selected?.top_five)], ["Effective contributors", formatNumber(selected?.effective_contributors, 1)]].map(([label, value]) => <div key={label}><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-2xl tabular-nums text-white">{value}</p></div>)}</div>
        <div className="max-h-[430px] space-y-4 overflow-y-auto pr-2">{selected?.players.map((player, i) => <div key={player.player} className="flex items-center gap-3"><span className="w-4 text-xs text-slate-600">{i + 1}</span><PlayerPortrait name={player.player} src={player.photo_url} size="h-8 w-8" /><div className="min-w-0 flex-1"><div className="mb-1.5 flex justify-between gap-3 text-xs"><span className="truncate text-slate-300">{player.player}</span><span className="tabular-nums text-white">{percent(player.share)}</span></div><div className="h-1.5 rounded-full bg-white/5"><div className="h-full rounded-full bg-[#e4ba73]" style={{ width: `${player.share}%` }} /></div></div></div>)}{!selected?.players.length && <p className="text-sm text-slate-500">No player production available.</p>}</div>
        <p className="mt-6 text-xs leading-5 text-slate-500">Shares use all stored player totals for this team. Effective contributors = 1 / sum of squared shares: five equal contributors gives 5; one player producing everything gives 1. Concentration describes dependence, not player quality.</p>
    </div>;
}
