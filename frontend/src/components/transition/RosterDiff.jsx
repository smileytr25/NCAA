import { PlayerPortrait } from "../ui";

function DiffPlayer({ player, side }) {
    if (!player) return <div className="hidden min-h-16 items-center px-4 text-slate-700 md:flex">—</div>;
    const removed = player.status === "departed";
    const added = side === "current" && player.status !== "returning";
    const tone = removed ? "bg-rose-400/[0.07]" : added ? "bg-emerald-400/[0.07]" : "";
    return <div className={`flex min-w-0 items-center gap-3 px-4 py-3 ${tone}`}>
        <span className={`w-3 shrink-0 font-mono text-lg ${removed ? "text-rose-400" : added ? "text-emerald-400" : "text-slate-600"}`}>{removed ? "−" : added ? "+" : "·"}</span>
        <PlayerPortrait name={player.player} src={player.photo_url} size="h-8 w-8" />
        <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium text-slate-200">{player.player}</p>
            <p className="mt-0.5 truncate text-[11px] text-slate-500">{[player.jersey_number != null ? `#${player.jersey_number}` : null, player.class_year, player.height].filter(Boolean).join(" · ") || "Roster metadata unavailable"}</p></div>
        <span className={`shrink-0 text-[10px] font-medium ${removed ? "text-rose-300" : added ? "text-emerald-300" : "text-slate-500"}`}><span className="block text-[9px] text-slate-400 md:hidden">{side === "previous" ? "Previous" : "Current"}</span>{removed ? "Departed" : added ? player.status === "transfer" ? "Transfer" : player.status === "freshman" ? "Freshman" : "New" : player.status === "unknown" ? "Prior roster" : "Returning"}</span>
    </div>;
}

export default function RosterDiff({ data }) {
    const currentById = new Map(data.current_roster.map((row) => [row.player_id, row]));
    const used = new Set();
    const pairs = data.previous_roster.map((before) => {
        const after = (before.player_id ? currentById.get(before.player_id) : data.returning.find((row) => row.player === before.player)) || null;
        if (after) used.add(after.player_id);
        return { before, after };
    });
    for (const after of data.current_roster) if (!used.has(after.player_id)) pairs.push({ before: null, after });
    return <div className="overflow-hidden rounded-xl border border-white/10">
        <div className="grid grid-cols-2 border-b border-white/10 bg-[#141c2a] text-xs font-medium text-slate-400"><div className="px-4 py-4">Previous · {data.previous_season}</div><div className="border-l border-white/10 px-4 py-4">Current · {data.season}</div></div>
        {pairs.map(({ before, after }, index) => <div key={before?.player_id || after?.player_id || `${before?.player}-${index}`} className="grid border-b border-white/5 last:border-0 md:grid-cols-2">
            <DiffPlayer player={before} side="previous" /><div className="md:border-l md:border-white/10"><DiffPlayer player={after} side="current" /></div>
        </div>)}
        {!pairs.length && <p className="p-6 text-sm text-slate-500">Import the two season rosters to see player changes.</p>}
    </div>;
}
