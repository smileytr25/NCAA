import { Link } from "react-router-dom";
import { formatNumber } from "../lib/api";
import { PlayerPortrait, SectionHeading } from "./ui";

export default function TeamRoster({ roster, team }) {
    const hasMetadata = roster.some((player) => player.player_id);
    const hasProduction = roster.some((player) => player.gp > 0);
    return <section className="mt-12">
        <SectionHeading title={hasProduction ? "Roster production" : "Roster"} caption={hasProduction ? "Per game averages · scoring order within team" : "Season roster · production available after games are played"} />
        <div className="overflow-x-auto rounded-xl border border-white/10">
            <table className="w-full min-w-[620px] text-left text-sm">
                <thead className="bg-white/5 text-xs uppercase tracking-wider text-slate-500">
                    <tr><th className="px-4 py-3">Player</th>
                        {hasMetadata && ["#", "Class", "Height", "Weight"].map((label) => <th key={label} className="px-4 py-3">{label}</th>)}
                        {hasProduction && ["GP", "PTS", "REB", "AST"].map((label) => <th key={label} className="px-4 py-3 text-right">{label}</th>)}
                    </tr>
                </thead>
                <tbody>{roster.map((row) => {
                    const identity = <><PlayerPortrait name={row.player} src={row.photo_url} size="h-8 w-8" /><span><span className="block">{row.player}</span>{row.scoring_rank != null && <span className="text-[11px] font-normal text-slate-500">#{row.scoring_rank} team scoring</span>}</span></>;
                    return <tr key={row.player_id || row.player} className="border-t border-white/5">
                        <td className="px-4 py-3">{row.gp > 0
                            ? <Link to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(team)}`} className="flex items-center gap-3 font-medium text-white hover:text-[#e4ba73]">{identity}</Link>
                            : <div className="flex items-center gap-3 font-medium text-white">{identity}</div>}</td>
                        {hasMetadata && <><td className="px-4 py-3 text-slate-400">{row.jersey_number ?? "—"}</td><td className="px-4 py-3 text-slate-400">{row.class_year || "—"}</td><td className="px-4 py-3 text-slate-400">{row.height || "—"}</td><td className="px-4 py-3 text-slate-400">{row.weight != null ? `${row.weight} lb` : "—"}</td></>}
                        {hasProduction && <><td className="px-4 py-3 text-right text-slate-400">{row.gp}</td>{["pts", "trb", "ast"].map((stat) => <td key={stat} className="px-4 py-3 text-right tabular-nums">{formatNumber(row[stat])}</td>)}</>}
                    </tr>;
                })}</tbody>
            </table>
            {!roster.length && <p className="p-5 text-sm text-slate-500">No roster data yet.</p>}
        </div>
    </section>;
}
