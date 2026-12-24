import { Link } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { formatDate } from "../../lib/api";
import { DataState, SkeletonRows, TeamMark } from "../ui";

const SOURCE = { kalshi: "Kalshi", odds_api: "Sportsbooks" };
const pct = (p) => (p == null ? "—" : p >= 0.1 ? `${Math.round(p * 100)}%` : `${(p * 100).toFixed(1)}%`);
const move = (change) => (change == null ? null : Math.abs(change) < 0.0005 ? "0.0" : `${change > 0 ? "+" : "−"}${(Math.abs(change) * 100).toFixed(1)}`);

/** National title chances from the prediction market and the sportsbooks, with each team's move over a week. */
export default function TitleMarket() {
    const { data, loading, error } = useApi("/market/title-odds");
    const rows = (data?.rows || []).slice(0, 25);
    const sources = Object.entries(data?.sources || {});
    return <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={10} />} empty={rows.length === 0 ? "No title odds have been captured yet." : null}>
        <p className="mb-4 text-sm text-slate-300">What the betting markets give each team to win the national title. {sources.map(([key, info]) => `${SOURCE[key] || key} as of ${formatDate(info.date)}`).join(" · ")}. Sportsbook prices have the bookmakers’ margin removed. Week averages the title-chance change across sources with both snapshots, in percentage points. The earlier snapshot is at least seven days older. A dash means no comparable snapshot.</p>
        <div className="table-wrap"><table className="data-table min-w-[560px]">
            <thead><tr><th scope="col" className="w-12 num">#</th><th scope="col">Team</th><th scope="col" className="num">Title chance</th>{sources.map(([key]) => <th scope="col" key={key} className="num">{SOURCE[key] || key}</th>)}<th scope="col" className="num">Week (pp)</th></tr></thead>
            <tbody>{rows.map((row, index) => <tr key={row.team}>
                <td className="num muted">{index + 1}</td>
                <td><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex items-center gap-3 font-medium text-slate-100 transition-colors hover:text-accent"><TeamMark name={row.team} src={row.logo_url} size="h-7 w-7" />{row.team}</Link></td>
                <td className="num strong">{pct(row.probability)}</td>
                {sources.map(([key]) => <td key={key} className="num">{pct(row.by_source?.[key])}</td>)}
                <td className={`num ${row.change > 0 ? "text-emerald-300" : row.change < 0 ? "text-rose-300" : "muted"}`}>{move(row.change) ?? "—"}</td>
            </tr>)}</tbody>
        </table></div>
    </DataState>;
}
