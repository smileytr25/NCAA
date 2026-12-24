import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Star } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { formatDate, formatNumber } from "../lib/api";
import { DataState, PageHeading, PageShell, PlayerPortrait, Segmented, Select, SkeletonRows, Tabs, TeamMark } from "../components/ui";

const VIEWS = [{ key: "recruits", label: "Recruits" }, { key: "classes", label: "Team classes" }, { key: "mock", label: "NBA mock draft" }];

function Stars({ count }) {
    if (!count) return null;
    return <span className="inline-flex items-center gap-0.5 text-caution" aria-label={`${count}-star`}>
        {Array.from({ length: count }, (_, index) => <Star key={index} aria-hidden="true" size={11} strokeWidth={0} fill="currentColor" />)}
    </span>;
}

function TeamLink({ team, logo, children, className = "" }) {
    const content = <><TeamMark name={team} src={logo} size="h-8 w-8" />{children}</>;
    return team
        ? <Link to={`/teams/${encodeURIComponent(team)}`} aria-label={children ? undefined : team} title={children ? undefined : team} className={`flex items-center gap-2.5 transition-colors hover:text-accent ${className}`}>{content}</Link>
        : <span className={`flex items-center gap-2.5 ${className}`}>{content}</span>;
}

function ClassPicker({ data, onChange }) {
    if (!data?.classes?.length || data.classes.length < 2) return null;
    return <Segmented size="sm" label="Recruiting class" value={String(data.class_year)} onChange={onChange}
        options={data.classes.map((year) => [String(year), `Class of ${year}`])} />;
}

function Recruits({ classYear, onClass }) {
    const { data, loading, error } = useApi("/scouting/recruits", classYear ? { class: classYear } : {});
    const rows = data?.recruits || [];
    return <>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <ClassPicker data={data} onChange={onClass} />
            {data?.fetched_at && <p className="text-[13px] text-slate-500">ESPN SC Next 300 · updated {formatDate(data.fetched_at)}</p>}
        </div>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={12} />} empty={!loading && !rows.length ? "Recruiting rankings haven’t been imported yet." : null}>
            <ol className="card divide-y divide-line overflow-hidden">{rows.map((row) => <li key={row.espn_id} className="flex items-center gap-3 px-4 py-3 sm:gap-4 sm:px-5">
                <span className="w-7 shrink-0 text-right text-[15px] font-semibold tabular-nums text-slate-300">{row.national_rank}</span>
                <PlayerPortrait name={row.player} src={row.photo_url} size="h-11 w-11" />
                <div className="min-w-0 flex-1">
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5"><a href={row.source_url} target="_blank" rel="noreferrer" className="link inline-flex min-h-8 items-center text-[15px] font-semibold">{row.player}</a><Stars count={row.stars} /></p>
                    <p className="mt-0.5 truncate text-[13px] text-slate-400">{[row.hometown, row.high_school].filter(Boolean).join(" · ")}</p>
                    <p className="mt-0.5 truncate text-sm tabular-nums text-slate-400">{[row.position, row.height, row.weight ? `${row.weight} lb` : null, row.grade ? `Grade ${row.grade}` : null,
                        row.position_rank ? `No. ${row.position_rank} ${row.position}` : null, row.state_rank && row.state ? `No. ${row.state_rank} in ${row.state}` : null].filter(Boolean).join(" · ")}</p>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1 text-right">
                    {row.committed_team
                        ? <TeamLink team={row.committed_team} logo={row.team_logo_url}><span className="sr-only text-[13px] font-medium text-slate-200 sm:not-sr-only">{row.committed_team}</span></TeamLink>
                        : <span className="text-[13px] text-slate-500">Uncommitted</span>}
                    {row.committed_team && row.status && <span className={`text-[13px] font-medium ${row.status === "Signed" ? "text-positive" : "text-slate-500"}`}>{row.status}</span>}
                </div>
            </li>)}</ol>
        </DataState>
    </>;
}

function Classes({ classYear, onClass }) {
    const { data, loading, error } = useApi("/scouting/classes", classYear ? { class: classYear } : {});
    const [conference, setConference] = useState("");
    const conferences = data?.conferences || [];
    const filtered = conferences.includes(conference) ? conference : "";
    const teams = (data?.teams || []).filter((team) => !filtered || team.conference === filtered);
    return <>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <ClassPicker data={data} onChange={onClass} />
            {conferences.length > 0 && <Select size="sm" aria-label="Conference" value={filtered} onChange={(event) => setConference(event.target.value)}>
                <option value="">National</option>{conferences.map((name) => <option key={name}>{name}</option>)}
            </Select>}
        </div>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={12} />} empty={!loading && !teams.length ? "Recruiting rankings haven’t been imported yet." : null}>
            <p className="mb-4 text-sm text-slate-300">Points combine recruit grades. Higher grades contribute more, and each additional commit contributes less weight. Conf. is rank within the team’s conference.</p>
            <div className="table-wrap"><table className="data-table min-w-[720px]">
                <thead><tr><th className="w-16 num">{filtered ? "Conf." : "Rank"}</th><th>Team</th>{filtered ? <th className="num">National</th> : <><th>Conference</th><th className="num">Conf.</th></>}<th className="num">Points</th><th>Commits</th></tr></thead>
                <tbody>{teams.map((team) => <tr key={team.team}>
                    <td className="num strong">{filtered ? team.conference_rank : team.rank}</td>
                    <td><TeamLink team={team.team} logo={team.logo_url} className="font-medium text-slate-100">{team.team}</TeamLink></td>
                    {filtered ? <td className="num muted">{team.rank}</td> : <><td className="muted">{team.conference || "—"}</td><td className="num muted">{team.conference_rank ?? "—"}</td></>}
                    <td className="num">{formatNumber(team.points, 1)}</td>
                    <td className="text-[13px] text-slate-300">{team.commits.map((commit) => commit.national_rank ? `No. ${commit.national_rank} ${commit.player}` : commit.player).join(" · ")}</td>
                </tr>)}</tbody>
            </table></div>
        </DataState>
    </>;
}

function MockDraft() {
    const { data, loading, error } = useApi("/scouting/mock-draft");
    const picks = data?.picks || [];
    const rounds = [...new Set(picks.map((pick) => pick.round))];
    return <>
        <p className="mb-4 text-[13px] text-slate-500">{data?.draft_year ? `${data.draft_year} mock draft` : "Mock draft"} from <a href={data?.source_url} target="_blank" rel="noreferrer" className="hover:text-accent">Tankathon</a>{data?.source_updated_at ? ` · rankings updated ${formatDate(data.source_updated_at)}` : ""}. Draft order follows the current NBA standings.</p>
        <DataState loading={loading} error={error} skeleton={<SkeletonRows rows={12} />} empty={!loading && !picks.length ? "The mock draft hasn’t been imported yet." : null}>
            {rounds.map((round) => <section key={round} className="mb-8">
                <h2 className="mb-3 text-[15px] font-semibold text-slate-100">Round {round}</h2>
                <ol className="card divide-y divide-line overflow-hidden">{picks.filter((pick) => pick.round === round).map((pick) => <li key={pick.pick} className="flex items-center gap-3 px-4 py-3 sm:gap-4 sm:px-5">
                    <span className="w-7 shrink-0 text-right text-[15px] font-semibold tabular-nums text-slate-300">{pick.pick}</span>
                    <div className="flex w-28 shrink-0 flex-col items-center gap-1 text-center text-sm leading-tight text-slate-200" title={pick.traded_from ? `${pick.nba_team}, from ${pick.traded_from}` : pick.nba_team}>
                        <TeamMark name={pick.nba_team} src={pick.nba_logo_url} size="h-8 w-8" />
                        <span>{pick.nba_team}</span>
                        {pick.traded_from && <span className="text-slate-300">via {pick.traded_from}</span> }
                    </div>
                    <PlayerPortrait name={pick.player} src={pick.photo_url} size="h-11 w-11" />
                    <div className="min-w-0 flex-1">
                        {pick.college_team
                            ? <Link to={`/players/${encodeURIComponent(pick.player)}?team=${encodeURIComponent(pick.college_team)}`} className="truncate text-[15px] font-semibold text-slate-100 hover:text-accent">{pick.player}</Link>
                            : <p className="truncate text-[15px] font-semibold text-slate-100">{pick.player}</p>}
                        <p className="mt-0.5 truncate text-sm tabular-nums text-slate-400">{[pick.position, pick.height, pick.weight ? `${pick.weight} lb` : null, pick.class_label, pick.age ? `${formatNumber(pick.age)} yrs` : null].filter(Boolean).join(" · ")}</p>
                        {pick.stats?.pts != null && <p className="mt-0.5 truncate text-[12px] tabular-nums text-slate-400">{formatNumber(pick.stats.pts)} pts · {formatNumber(pick.stats.reb)} reb · {formatNumber(pick.stats.ast)} ast</p>}
                    </div>
                    <div className="shrink-0 text-right text-[13px] text-slate-300">
                        {pick.college_team
                            ? <TeamLink team={pick.college_team} logo={pick.college_logo_url} className="flex-row-reverse font-medium"><span className="hidden sm:inline">{pick.college_team}</span></TeamLink>
                            : <span className="text-slate-400">{pick.school}</span>}
                    </div>
                </li>)}</ol>
            </section>)}
        </DataState>
    </>;
}

export default function Scouting() {
    const [params, setParams] = useSearchParams();
    const view = VIEWS.some((item) => item.key === params.get("view")) ? params.get("view") : "recruits";
    const classYear = params.get("class");
    const update = (changes) => setParams((current) => {
        const next = new URLSearchParams(current);
        for (const [key, value] of Object.entries(changes)) value ? next.set(key, value) : next.delete(key);
        return next;
    }, { replace: true });
    return <PageShell>
        <PageHeading title="Scouting" description="The incoming recruiting class, where it’s headed, and who the NBA is watching." />
        <Tabs label="Scouting views" items={VIEWS} value={view} onChange={(key) => update({ view: key === "recruits" ? null : key })} panelId="scouting-panel" className="mb-6" />
        <div id="scouting-panel" role="tabpanel" aria-labelledby={`${view}-tab`}>
            {view === "recruits" && <Recruits classYear={classYear} onClass={(value) => update({ class: value })} />}
            {view === "classes" && <Classes classYear={classYear} onClass={(value) => update({ class: value })} />}
            {view === "mock" && <MockDraft />}
        </div>
    </PageShell>;
}
