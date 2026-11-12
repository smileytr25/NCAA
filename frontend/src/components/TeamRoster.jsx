import { Link } from "react-router-dom";
import { formatNumber } from "../lib/api";
import { PlayerPortrait, SectionHeading } from "./ui";

export default function TeamRoster({ roster, team }) {
    const hasMetadata = roster.some((player) => player.player_id);
    const hasProduction = roster.some((player) => player.gp > 0);
    return <section className="mt-14">
        <SectionHeading title="Roster" caption={hasProduction ? "Per-game averages, ordered by scoring" : "Season roster · production appears after games are played"} />
        <div className="table-wrap">
            <table className="data-table min-w-[620px]">
                <thead>
                    <tr><th>Player</th>
                        {hasMetadata && ["No.", "Class", "Height", "Weight"].map((label) => <th key={label}>{label}</th>)}
                        {hasProduction && ["GP", "PTS", "REB", "AST"].map((label) => <th key={label} className="num">{label}</th>)}
                    </tr>
                </thead>
                <tbody>{roster.map((row) => {
                    const identity = <><PlayerPortrait name={row.player} src={row.photo_url} size="h-8 w-8" /><span className="min-w-0"><span className="block truncate font-medium text-slate-100">{row.player}</span>{row.scoring_rank != null && <span className="block text-[12px] text-slate-500">No. {row.scoring_rank} scorer</span>}</span></>;
                    return <tr key={row.player_id || row.player}>
                        <td>{row.gp > 0
                            ? <Link to={`/players/${encodeURIComponent(row.player)}?team=${encodeURIComponent(team)}`} className="flex items-center gap-3 transition-colors hover:[&_span]:text-accent">{identity}</Link>
                            : <div className="flex items-center gap-3">{identity}</div>}</td>
                        {hasMetadata && <><td className="muted">{row.jersey_number ?? "—"}</td><td className="muted">{row.class_year || "—"}</td><td className="muted">{row.height || "—"}</td><td className="muted">{row.weight != null ? `${row.weight} lb` : "—"}</td></>}
                        {hasProduction && <><td className="num muted">{row.gp}</td>{["pts", "trb", "ast"].map((stat) => <td key={stat} className={`num ${stat === "pts" ? "strong" : ""}`}>{formatNumber(row[stat])}</td>)}</>}
                    </tr>;
                })}</tbody>
            </table>
            {!roster.length && <p className="p-5 text-sm text-slate-500">No roster data yet.</p>}
        </div>
    </section>;
}
