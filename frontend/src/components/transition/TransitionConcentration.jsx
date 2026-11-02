import { PlayerPortrait, SectionHeading } from "../ui";
import { percent } from "../../lib/transition";

function departureColor(share) {
    if (share == null) return "text-slate-400";
    if (share < 25) return "text-emerald-300";
    if (share < 50) return "text-amber-300";
    return "text-rose-300";
}

export default function TransitionConcentration({ data, compact = false }) {
    const metrics = (data.concentration || []).filter((row) => ["pts", "ast", "mp"].includes(row.stat));
    if (!metrics.some((row) => row.total > 0)) return null;
    return <section className={compact ? "mt-6 border-t border-white/10 pt-5" : "mt-10"}>
        <SectionHeading title={compact ? "Production to replace" : "Where the production is moving"} caption={compact ? undefined : `Top-three contributors in each category in ${data.previous_season}; players can appear in multiple categories`} />
        <div className="grid gap-4 md:grid-cols-3">{metrics.map((row) => <div key={row.stat} className={compact ? "text-sm" : "rounded-xl border border-white/10 bg-[#141c2a] p-5"}><p className="text-xs text-slate-500">{row.label} · previous top three</p><p className={`mt-2 text-2xl font-semibold ${departureColor(row.departed_top_three_share)}`}>{percent(row.departed_top_three_share)} <span className="text-xs font-normal text-slate-500">of team total departed</span></p>
            {!compact && <><p className="mt-2 text-xs text-slate-500">{row.departed_top_three ?? "—"} of the top three left · top-three share {percent(row.top_three)}</p><div className="mt-5 space-y-3">{row.players.slice(0, 3).map((player) => <div key={player.player} className="flex justify-between gap-3 text-xs"><div className="min-w-0"><p className="truncate text-slate-200">{player.player}</p><p className={`mt-1 ${player.departed === true ? "text-rose-300" : player.departed === false ? "text-slate-500" : "text-amber-200/70"}`}>{player.departed == null ? "Current roster unavailable" : player.departed ? "Departed" : "Returning"}</p></div><span className="tabular-nums text-slate-300">{percent(player.share)}</span></div>)}</div></>}
        </div>)}</div>
        {!compact && <>
            <div className="mb-4 mt-8"><h3 className="text-base font-semibold text-white">Incoming roles at previous teams</h3><p className="mt-1 text-sm text-slate-500">Last season’s share of each source team’s player production, with rank within that team.</p></div>
            {!data.transfers.length ? <p className="text-sm text-slate-500">No incoming transfers identified.</p> : <div className="grid gap-4 md:grid-cols-2">{data.transfers.map((player) => <div key={player.player_id} className="rounded-xl border border-white/10 bg-[#141c2a] p-5"><div className="mb-5 flex items-center gap-3"><PlayerPortrait name={player.player} src={player.photo_url} size="h-10 w-10" /><div><p className="font-medium text-white">{player.player}</p><p className="mt-1 text-xs text-slate-500">From {player.previous_teams.join(" · ")}</p></div></div>
                {!player.production_roles?.length ? <p className="text-xs text-slate-500">Previous-team statistics unavailable.</p> : player.production_roles.map((role) => <div key={role.team}>{player.production_roles.length > 1 && <p className="mb-3 text-xs text-slate-400">{role.team}</p>}<div className="grid grid-cols-3 gap-3">{["pts", "ast", "mp"].map((stat) => { const share = role.shares.find((s) => s.stat === stat); return <div key={stat}><p className="text-[10px] uppercase tracking-wider text-slate-500">{share?.label}</p><p className="mt-2 text-xl tabular-nums text-[#e4ba73]">{percent(share?.share)}</p><p className="mt-1 text-xs text-slate-500">{share?.rank ? `#${share.rank} on team` : "No production"}</p></div>; })}</div></div>)}
            </div>)}</div>}
            <p className="mt-4 text-xs leading-5 text-slate-500">Departure percentages above count only last year’s top three players in each category. The returning-production section covers the whole roster. Incoming shares use different source teams and are not added together or projected onto this season.</p>
        </>}
    </section>;
}
