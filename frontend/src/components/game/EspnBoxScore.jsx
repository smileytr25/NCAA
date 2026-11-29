import { useState } from "react";
import { Link } from "react-router-dom";
import { PlayerPortrait, Segmented } from "../ui";
import { rotation } from "../../lib/gameCenter";

const COLUMNS = [["min", "MIN"], ["pts", "PTS"], ["reb", "REB"], ["ast", "AST"], ["stl", "STL"], ["blk", "BLK"], ["to", "TO"], ["pf", "PF"], ["fg", "FG"], ["three", "3PT"], ["ft", "FT"]];
const TOTALS = { reb: "reb", ast: "ast", stl: "stl", blk: "blk", to: "to", pf: "pf", fg: "fg", three: "three", ft: "ft" };

function PlayerRow({ row, team }) {
    const fouledUp = Number(row.pf) >= 4;
    return <tr>
        <td>
            <Link to={`/players/${encodeURIComponent(row.name)}?team=${encodeURIComponent(team)}`} className="flex items-center gap-3 font-medium text-slate-100 transition-colors hover:text-accent">
                <PlayerPortrait name={row.name} src={row.headshot} size="h-8 w-8" />
                <span className="min-w-0"><span className="block truncate">{row.name}</span>
                    <span className="block text-[11.5px] font-normal text-slate-500">{[row.jersey && `#${row.jersey}`, row.position].filter(Boolean).join(" · ")}{row.ejected ? " · Ejected" : ""}</span></span>
            </Link>
        </td>
        {COLUMNS.map(([key]) => <td key={key} className={`num ${key === "pts" ? "strong" : ""} ${key === "pf" && fouledUp ? "text-[#ff8a82]" : ""} ${key === "min" ? "muted" : ""}`}>{row[key] ?? "—"}</td>)}
    </tr>;
}

/** ESPN's box score, one team at a time: starters, bench, and team totals. Updates with the live feed. */
export default function EspnBoxScore({ center }) {
    const teams = center?.teams || {};
    const [side, setSide] = useState("away");
    const team = teams[side];
    if (!team?.players?.length) return null;
    const { starters, bench, idle } = rotation(team.players);
    const stats = team.stats || {};
    const section = (title, rows) => rows.length > 0 && <>
        <tr><th colSpan={COLUMNS.length + 1} className="!pt-4 text-left text-[11.5px] font-medium uppercase tracking-[0.06em] text-slate-500">{title}</th></tr>
        {rows.map((row) => <PlayerRow key={row.id || row.name} row={row} team={team.name} />)}
    </>;
    return <section aria-labelledby="box-title" className="mt-10">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div>
                <h2 id="box-title" className="text-xl font-semibold tracking-[-0.015em] text-slate-100">Box score</h2>
                <p className="mt-1 text-sm text-slate-400">{center.live ? "Live from ESPN, refreshed every 15 seconds." : "From ESPN."} Four fouls are marked in red.</p>
            </div>
            <Segmented label="Team" value={side} onChange={setSide} options={[["away", teams.away?.name], ["home", teams.home?.name]].filter(([, name]) => name)} />
        </div>
        <div className="table-wrap"><table className="data-table min-w-[900px]">
            <thead><tr><th>Player</th>{COLUMNS.map(([key, name]) => <th key={key} className="num">{name}</th>)}</tr></thead>
            <tbody>
                {section("Starters", starters)}
                {section("Bench", bench)}
                <tr className="border-t border-line-strong">
                    <td className="font-semibold text-slate-100">Team</td>
                    <td className="num muted" />
                    <td className="num strong">{team.score ?? "—"}</td>
                    {Object.values(TOTALS).map((key) => <td key={key} className="num font-medium">{stats[key] ?? "—"}</td>)}
                </tr>
            </tbody>
        </table></div>
        {idle.length > 0 && <p className="mt-2 text-[12px] text-slate-500">Hasn’t played: {idle.map((row) => row.name).join(", ")}</p>}
    </section>;
}
