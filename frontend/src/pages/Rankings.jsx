import Methodology from "../components/ui/Methodology";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useTimepoint } from "../hooks/useTimepoint";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, PageHeading, PageShell, SearchField, Segmented, Select, SkeletonRows, TeamMark } from "../components/ui";

const sources = [["net", "NET"], ["kenpom", "KenPom"], ["trank", "T-Rank"], ["ap", "AP poll"]];

function Rankings() {
    const { asOf } = useTimepoint();
    const [team,setTeam] = useState("");
    const [source, setSource] = useState(() => new URLSearchParams(window.location.search).get("source") === "ap" ? "ap" : "net");
    const [conference, setConference] = useState("");
    const [pollDate, setPollDate] = useState("");
    const { data, loading, error } = useApi("/rankings", { source, ...(source === "ap" && pollDate ? { poll_date: pollDate } : {}) });
    const conferences = [...new Set((data?.rows || []).map((row) => row.conference).filter(Boolean))].sort();
    const rows = (data?.rows || []).filter((row) => (!conference || row.conference === conference) && row.team.toLowerCase().includes(team.trim().toLowerCase()));
    const trankAge = (Date.parse(asOf) - Date.parse(data?.through_date)) / 86400000;
    return <PageShell>
        <PageHeading title="Rankings" description="Compare published team rankings and polls as of the date you’re viewing." />
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <Segmented label="Ranking source" value={source} onChange={(key) => { setSource(key); setConference(""); if (key !== "ap") setPollDate(""); }} options={sources} />
            <SearchField value={team} onChange={setTeam} aria-label="Find a ranked team" placeholder="Find a ranked team" className="min-w-48 flex-1 sm:max-w-xs"/>
            {source === "ap"
                ? <Select aria-label="Select AP poll date" value={pollDate || data?.selected_poll?.poll_date || ""} onChange={(event) => setPollDate(event.target.value)} wrapClassName="w-full sm:w-64"><option value="">Latest poll for selected season</option>{(data?.polls || []).map((poll) => <option key={poll.poll_id} value={poll.poll_date}>{formatDate(poll.poll_date)} · {poll.season}</option>)}</Select>
                : <Select aria-label="Filter rankings by conference" value={conference} onChange={(event) => setConference(event.target.value)} wrapClassName="w-full sm:w-60"><option value="">All conferences</option>{conferences.map((name) => <option key={name}>{name}</option>)}</Select>}
        </div>
        {source === "trank" && <Methodology><p><strong>Barthag</strong> is the chance of beating an average Division I team on a neutral court (0 to 1). <strong>WAB</strong> is wins above bubble, the difference between actual wins and the wins a bubble team would be expected to earn against that schedule.</p></Methodology>}
        {data?.through_date && <p className="mb-5 text-sm text-slate-300">{source === "ap" ? "Poll of" : "Updated"} {formatDate(data.through_date)} · {rows.length} teams{source === "ap" && data?.records_through_date ? ` · Records through ${formatDate(data.records_through_date)}` : ""}</p>}
        {source === "trank" && trankAge > 2 && <p role="status" className="mb-4 text-sm text-caution">T-Rank is {trankAge} days behind the selected date.</p>}
        {source === "net" && data?.pending && !loading ? <div className="card mt-5 flex flex-col items-start gap-4 p-6 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-[14px] leading-6 text-slate-400"><span className="font-semibold text-slate-100">This season’s NET isn’t out yet.</span> The NCAA first publishes it in early December.</p>
            <button type="button" onClick={() => setSource("kenpom")} className="btn btn-secondary shrink-0">See KenPom</button>
        </div> : <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={12} />} empty={rows.length === 0 ? "No rankings are available for this selection." : null}>
            <div className="table-wrap"><table className="data-table min-w-[680px]">
                <thead><tr><th className="w-16 num">Rank</th><th>Team</th><th>Conference</th><th className="num">Record</th>{source === "net" && <><th className="num">Quad 1</th><th className="num">Quad 2</th></>}{source === "kenpom" && <><th className="num">Net rating</th><th className="num">Offense</th><th className="num">Defense</th></>}{source === "trank" && <><th className="num" title="Barthag: chance to beat an average D-I team on a neutral floor">Barthag</th><th className="num">Offense</th><th className="num">Defense</th><th className="num" title="Wins above bubble: wins beyond what a bubble team would have against this schedule">WAB</th></>}{source === "ap" && <th className="num">Points</th>}</tr></thead>
                <tbody>{rows.map((row) => <tr key={row.team}>
                    <td className="num strong">{row.rank}</td>
                    <td><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex items-center gap-3 font-medium text-slate-100 transition-colors hover:text-accent"><TeamMark name={row.team} src={row.logo_url} size="h-7 w-7" />{row.team}</Link></td>
                    <td className="muted">{row.conference || "—"}</td>
                    <td className="num">{row.record || `${row.wins ?? "—"}–${row.losses ?? "—"}`}</td>
                    {source === "net" && <><td className="num">{row.quad1_wins}–{row.quad1_losses}</td><td className="num">{row.quad2_wins}–{row.quad2_losses}</td></>}
                    {source === "kenpom" && <><td className="num strong">{formatNumber(row.net_rating)}</td><td className="num">{formatNumber(row.off_rating)}</td><td className="num">{formatNumber(row.def_rating)}</td></>}
                    {source === "trank" && <><td className="num strong">{formatNumber(row.barthag, 3)}</td><td className="num">{formatNumber(row.off_rating)} <span className="text-slate-500">#{row.off_rating_rank}</span></td><td className="num">{formatNumber(row.def_rating)} <span className="text-slate-500">#{row.def_rating_rank}</span></td><td className="num">{formatNumber(row.wab)}</td></>}
                    {source === "ap" && <td className="num">{row.points}</td>}
                </tr>)}</tbody>
            </table></div>
        </DataState>}
    </PageShell>;
}

export default Rankings;
