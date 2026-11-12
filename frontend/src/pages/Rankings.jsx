import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, PageHeading, PageShell, Segmented, Select, SkeletonRows, TeamMark } from "../components/ui";

const sources = [["net", "NET"], ["kenpom", "KenPom"], ["ap", "AP poll"]];

function Rankings() {
    const [source, setSource] = useState("net");
    const [conference, setConference] = useState("");
    const [pollDate, setPollDate] = useState("");
    const { data, loading, error } = useApi("/rankings", { source, ...(source === "ap" && pollDate ? { poll_date: pollDate } : {}) });
    const conferences = [...new Set((data?.rows || []).map((row) => row.conference).filter(Boolean))].sort();
    const rows = (data?.rows || []).filter((row) => !conference || row.conference === conference);
    return <PageShell>
        <PageHeading title="Rankings" description="The systems that frame the season, each at its latest update for the date you’re viewing." />
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <Segmented label="Ranking source" value={source} onChange={(key) => { setSource(key); setConference(""); if (key !== "ap") setPollDate(""); }} options={sources} />
            {source === "ap"
                ? <Select aria-label="Select AP poll date" value={pollDate || data?.selected_poll?.poll_date || ""} onChange={(event) => setPollDate(event.target.value)} wrapClassName="w-full sm:w-64"><option value="">Latest poll for selected season</option>{(data?.polls || []).map((poll) => <option key={poll.poll_id} value={poll.poll_date}>{formatDate(poll.poll_date)} · {poll.season}</option>)}</Select>
                : <Select aria-label="Filter rankings by conference" value={conference} onChange={(event) => setConference(event.target.value)} wrapClassName="w-full sm:w-60"><option value="">All conferences</option>{conferences.map((name) => <option key={name}>{name}</option>)}</Select>}
        </div>
        <p className="mb-5 text-[13px] text-slate-500">{source === "ap" ? "Poll of" : "Updated"} {formatDate(data?.through_date)} · {rows.length} teams{source === "ap" && data?.records_through_date ? ` · Records through ${formatDate(data.records_through_date)}` : ""}</p>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={12} />} empty={rows.length === 0 ? "No rankings are available for this selection." : null}>
            <div className="table-wrap"><table className="data-table min-w-[680px]">
                <thead><tr><th className="w-16 num">Rank</th><th>Team</th><th>Conference</th><th className="num">Record</th>{source === "net" && <><th className="num">Quad 1</th><th className="num">Quad 2</th></>}{source === "kenpom" && <><th className="num">Net rating</th><th className="num">Offense</th><th className="num">Defense</th></>}{source === "ap" && <th className="num">Points</th>}</tr></thead>
                <tbody>{rows.map((row) => <tr key={row.team}>
                    <td className="num strong">{row.rank}</td>
                    <td><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex items-center gap-3 font-medium text-slate-100 transition-colors hover:text-accent"><TeamMark name={row.team} src={row.logo_url} size="h-7 w-7" />{row.team}</Link></td>
                    <td className="muted">{row.conference || "—"}</td>
                    <td className="num">{row.record || `${row.wins ?? "—"}–${row.losses ?? "—"}`}</td>
                    {source === "net" && <><td className="num">{row.quad1_wins}–{row.quad1_losses}</td><td className="num">{row.quad2_wins}–{row.quad2_losses}</td></>}
                    {source === "kenpom" && <><td className="num strong">{formatNumber(row.net_rating)}</td><td className="num">{formatNumber(row.off_rating)}</td><td className="num">{formatNumber(row.def_rating)}</td></>}
                    {source === "ap" && <td className="num">{row.points}</td>}
                </tr>)}</tbody>
            </table></div>
        </DataState>
    </PageShell>;
}

export default Rankings;
