import { Minus, Plus } from "lucide-react";
import { PlayerPortrait } from "../ui";

function DiffPlayer({ player, side }) {
    if (!player) return <div className="hidden min-h-16 items-center px-4 text-slate-600 md:flex">—</div>;
    const removed = player.status === "departed";
    const added = side === "current" && player.status !== "returning";
    const meta = [player.jersey_number != null ? `#${player.jersey_number}` : null, player.class_year, player.height].filter(Boolean).join(" · ");
    const tone = removed ? "bg-negative/[0.06]" : added ? "bg-positive/[0.06]" : "";
    const status = removed ? "Departed" : added ? player.status === "transfer" ? "Transfer" : player.status === "freshman" ? "Freshman" : "New" : player.status === "unknown" ? "Prior roster" : "Returning";
    return <div className={`flex min-h-16 min-w-0 items-center gap-3 px-4 py-2.5 ${tone}`}>
        <span aria-hidden="true" className={`flex w-4 shrink-0 justify-center ${removed ? "text-negative" : added ? "text-positive" : "text-slate-600"}`}>{removed ? <Minus size={14} strokeWidth={2.4} /> : added ? <Plus size={14} strokeWidth={2.4} /> : <span className="h-1 w-1 rounded-full bg-current" />}</span>
        <PlayerPortrait name={player.player} src={player.photo_url} size="h-8 w-8" />
        <div className="min-w-0 flex-1"><p className="truncate text-[14px] font-medium text-slate-100">{player.player}</p>
            {meta && <p className="mt-0.5 truncate text-[12px] text-slate-500">{meta}</p>}</div>
        <span className={`shrink-0 text-right text-[12px] font-medium ${removed ? "text-negative" : added ? "text-positive" : "text-slate-500"}`}><span className="block text-[11px] font-normal text-slate-500 md:hidden">{side === "previous" ? "Previous" : "Current"}</span>{status}</span>
    </div>;
}

export default function RosterDiff({ data }) {
    const currentById = new Map(data.current_roster.map((row) => [row.player_id, row]));
    const used = new Set();
    const returning = [];
    const departed = [];
    for (const before of data.previous_roster) {
        const after = (before.player_id ? currentById.get(before.player_id) : data.returning.find((row) => row.player === before.player)) || null;
        if (after) { used.add(after.player_id); returning.push({ before, after }); }
        else departed.push(before);
    }
    // Returning players line up first; newcomers then fill the slots beside departures.
    const newcomers = data.current_roster.filter((after) => !used.has(after.player_id));
    const pairs = [...returning, ...Array.from({ length: Math.max(departed.length, newcomers.length) },
        (_, index) => ({ before: departed[index] || null, after: newcomers[index] || null }))];
    return <div className="card overflow-hidden">
        <div className="grid grid-cols-2 text-[12px] font-medium text-slate-500" style={{ boxShadow: "inset 0 -1px 0 var(--color-line)" }}><div className="px-4 py-3">{data.previous_season}</div><div className="px-4 py-3" style={{ boxShadow: "inset 1px 0 0 var(--color-line)" }}>{data.season}</div></div>
        {pairs.map(({ before, after }, index) => <div key={before?.player_id || after?.player_id || `${before?.player}-${index}`} className="grid md:grid-cols-2" style={{ boxShadow: index ? "inset 0 1px 0 var(--color-line)" : undefined }}>
            <DiffPlayer player={before} side="previous" /><div className="md:shadow-[inset_1px_0_0_var(--color-line)]"><DiffPlayer player={after} side="current" /></div>
        </div>)}
        {!pairs.length && <p className="p-6 text-sm text-slate-500">Import the two season rosters to see player changes.</p>}
    </div>;
}
