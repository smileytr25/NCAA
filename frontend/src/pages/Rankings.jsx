import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, PageHeading, PageShell, TeamMark } from "../components/ui";

const sources = [["net", "NCAA NET"], ["kenpom", "KenPom"], ["ap", "AP poll"]];

function Rankings() {
    const [source, setSource] = useState("net");
    const [conference, setConference] = useState("");
    const [pollDate, setPollDate] = useState("");
    const { data, loading, error } = useApi("/rankings", { source, ...(source === "ap" && pollDate ? { poll_date: pollDate } : {}) });
    const conferences = [...new Set((data?.rows || []).map((row) => row.conference).filter(Boolean))].sort();
    const rows = (data?.rows || []).filter((row) => !conference || row.conference === conference);
    return <PageShell>
        <PageHeading eyebrow="The national picture" title="Rankings" description="Explore the systems that frame the college basketball season. Each table shows its latest available update." />
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3"><div className="flex flex-wrap gap-2" role="group" aria-label="Ranking source">{sources.map(([key, label]) => <button type="button" aria-pressed={source === key} key={key} onClick={() => { setSource(key); setConference(""); if (key !== "ap") setPollDate(""); }} className={`rounded-lg px-4 py-2 text-sm font-semibold ${source === key ? "bg-accent text-on-accent" : "border border-white/10 bg-surface text-slate-300 hover:text-white"}`}>{label}</button>)}</div><div className="flex flex-wrap gap-2">{source === "ap" && <select aria-label="Select AP poll date" value={pollDate || data?.selected_poll?.poll_date || ""} onChange={(event) => setPollDate(event.target.value)} className="rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm text-white"><option value="">Latest poll for selected season</option>{(data?.polls || []).map((poll) => <option key={poll.poll_id} value={poll.poll_date}>{formatDate(poll.poll_date)} · {poll.season}</option>)}</select>}{source !== "ap" && <select aria-label="Filter rankings by conference" value={conference} onChange={(event) => setConference(event.target.value)} className="rounded-lg border border-white/15 bg-surface px-3 py-2 text-sm text-white"><option value="">All conferences</option>{conferences.map((name) => <option key={name}>{name}</option>)}</select>}</div></div>
        <p className="mb-5 text-xs text-slate-500">{source === "ap" ? "AP poll as of" : "Latest available"}: {formatDate(data?.through_date)} · {rows.length} teams{source === "ap" && data?.records_through_date ? ` · Records through ${formatDate(data.records_through_date)}` : ""}</p>
        <DataState loading={loading} error={error} empty={rows.length === 0 ? "No rankings are available for this selection." : null}>
            <div className="overflow-x-auto rounded-xl border border-white/10"><table className="w-full min-w-[700px] text-left text-sm"><thead className="bg-surface text-xs uppercase tracking-wider text-slate-500"><tr><th className="px-4 py-3">Rank</th><th className="px-4 py-3">Team</th><th className="px-4 py-3">Conference</th><th className="px-4 py-3 text-right">Record</th>{source === "net" && <><th className="px-4 py-3 text-right">Quad 1</th><th className="px-4 py-3 text-right">Quad 2</th></>}{source === "kenpom" && <><th className="px-4 py-3 text-right">Net rating</th><th className="px-4 py-3 text-right">Off</th><th className="px-4 py-3 text-right">Def</th></>}{source === "ap" && <th className="px-4 py-3 text-right">Poll points</th>}</tr></thead><tbody>{rows.map((row) => <tr key={row.team} className="border-t border-white/5 hover:bg-white/[0.03]"><td className="px-4 py-3 font-semibold tabular-nums text-accent">{row.rank}</td><td className="px-4 py-3"><Link to={`/teams/${encodeURIComponent(row.team)}`} className="flex items-center gap-3 font-medium text-white hover:text-accent"><TeamMark name={row.team} src={row.logo_url} size="h-8 w-8" />{row.team}</Link></td><td className="px-4 py-3 text-slate-400">{row.conference || "—"}</td><td className="px-4 py-3 text-right tabular-nums">{row.record || `${row.wins ?? "—"}–${row.losses ?? "—"}`}</td>{source === "net" && <><td className="px-4 py-3 text-right tabular-nums">{row.quad1_wins}–{row.quad1_losses}</td><td className="px-4 py-3 text-right tabular-nums">{row.quad2_wins}–{row.quad2_losses}</td></>}{source === "kenpom" && <><td className="px-4 py-3 text-right tabular-nums">{formatNumber(row.net_rating)}</td><td className="px-4 py-3 text-right tabular-nums">{formatNumber(row.off_rating)}</td><td className="px-4 py-3 text-right tabular-nums">{formatNumber(row.def_rating)}</td></>}{source === "ap" && <td className="px-4 py-3 text-right tabular-nums">{row.points}</td>}</tr>)}</tbody></table></div>
        </DataState>
    </PageShell>;
}

export default Rankings;
