import { PlayerPortrait, SectionHeading } from "../ui";
import { percent } from "../../lib/transition";

function departureColor(share) {
    if (share == null) return "text-slate-400";
    if (share < 25) return "text-positive";
    if (share < 50) return "text-caution";
    return "text-negative";
}

export default function TransitionConcentration({ data, compact = false }) {
    const metrics = (data.concentration || []).filter((row) => ["pts", "ast", "mp"].includes(row.stat));
    if (!metrics.some((row) => row.total > 0)) return null;
    return <section className={compact ? "mt-8" : "mt-14"}>
        <SectionHeading as={compact ? "h3" : "h2"} title={compact ? "Production to replace" : "Where the production is moving"} caption={compact ? undefined : `Top-three contributors in each category in ${data.previous_season}; players can appear in more than one`} />
        <div className={compact ? "stat-grid md:grid-cols-3" : "grid gap-3 md:grid-cols-3"}>{metrics.map((row) => <div key={row.stat} className={compact ? "stat" : "card p-5"}>
            <p className="stat-label">{row.label} · previous top three</p>
            <p className={`stat-value ${departureColor(row.departed_top_three_share)}`}>{percent(row.departed_top_three_share)}</p>
            <p className="stat-detail">of team total departed</p>
            {!compact && <>
                <p className="mt-1 text-[12px] text-slate-500">{row.departed_top_three ?? "—"} of the top three left · top-three share {percent(row.top_three)}</p>
                <div className="mt-5 space-y-3 border-t border-line pt-4">{row.players.slice(0, 3).map((player) => <div key={player.player} className="flex items-center justify-between gap-3 text-[13px]">
                    <div className="min-w-0"><p className="truncate text-slate-200">{player.player}</p><p className={`mt-0.5 text-[12px] ${player.departed === true ? "text-negative" : player.departed === false ? "text-slate-500" : "text-caution/80"}`}>{player.departed == null ? "Current roster unavailable" : player.departed ? "Departed" : "Returning"}</p></div>
                    <span className="font-semibold tabular-nums text-slate-200">{percent(player.share)}</span>
                </div>)}</div>
            </>}
        </div>)}</div>
        {!compact && <>
            <div className="mb-4 mt-10"><h3 className="text-[17px] font-semibold text-slate-100">Incoming roles at previous teams</h3><p className="mt-1 text-sm text-slate-400">Last season’s share of each source team’s production, with rank on that team.</p></div>
            {!data.transfers.length ? <p className="text-sm text-slate-500">No incoming transfers identified.</p> : <div className="grid gap-3 md:grid-cols-2">{data.transfers.map((player) => <div key={player.player_id} className="card p-5">
                <div className="mb-5 flex items-center gap-3"><PlayerPortrait name={player.player} src={player.photo_url} size="h-10 w-10" /><div className="min-w-0"><p className="truncate font-semibold text-slate-100">{player.player}</p><p className="mt-0.5 truncate text-[13px] text-slate-500">From {player.previous_teams.join(" · ")}</p></div></div>
                {!player.production_roles?.length ? <p className="text-[13px] text-slate-500">Previous-team statistics unavailable.</p> : player.production_roles.map((role) => <div key={role.team}>{player.production_roles.length > 1 && <p className="mb-3 text-[13px] text-slate-400">{role.team}</p>}<div className="grid grid-cols-3 gap-3">{["pts", "ast", "mp"].map((stat) => { const share = role.shares.find((s) => s.stat === stat); return <div key={stat}><p className="stat-label">{share?.label}</p><p className="mt-1 text-xl font-semibold tabular-nums text-accent">{percent(share?.share)}</p><p className="mt-0.5 text-[12px] text-slate-500">{share?.rank ? `No. ${share.rank} on team` : "No production"}</p></div>; })}</div></div>)}
            </div>)}</div>}
            <p className="mt-4 text-[12px] leading-5 text-slate-500">Departure percentages above count only last year’s top three players in each category. The returning-production section covers the whole roster. Incoming shares use different source teams and are not added together or projected onto this season.</p>
        </>}
    </section>;
}
