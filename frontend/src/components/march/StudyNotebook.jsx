import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, Trash2 } from "lucide-react";
import { formatDate } from "../../lib/api";
import { activeNotebook, gameTeams, notebookEntryMatches } from "../../lib/marchNotebook";
import { FilmGameDetails } from "./StudyCards";
import EvidenceBrief from "./EvidenceBrief";
import { SearchField, SectionHeading } from "../ui";
import { Select } from "../ui/Field";
import Disclosure from "../ui/Disclosure";
import AiAssessmentCard from "../companion/AiAssessmentCard";

export const noteField = "field mt-2 min-h-[7rem] text-[14px]";

const READS = ["Investigating", "Trust the process", "Matchup dependent", "Proceed with caution"];

export default function StudyNotebook({ entries, update, remove, onExplore, onTeamNotes }) {
    const [query, setQuery] = useState("");
    const allItems = Object.values(activeNotebook(entries));
    const items = allItems.filter((item) => notebookEntryMatches(item, query));
    const completed = Object.values(entries).filter((item) => item.kind === "game" && item.watched).length;
    return <section aria-label="My notebook">
        <SectionHeading title="Your notebook" caption="Keep notes for each team while you watch. Mark a game studied to move it into Team notes. Saved in this browser, by season." action={completed > 0 ? <button type="button" onClick={onTeamNotes} className="inline-flex h-8 items-center gap-0.5 text-sm font-medium text-accent hover:text-accent-hover">{completed} completed {completed === 1 ? "study" : "studies"}<ChevronRight aria-hidden="true" size={16} strokeWidth={2} /></button> : null} />
        {allItems.length > 0 && <div className="mb-5 flex flex-wrap items-center gap-3"><SearchField aria-label="Search your notebook" value={query} onChange={setQuery} placeholder="Search teams or conferences" className="w-full sm:max-w-sm" />{query.trim() && <p role="status" className="text-[13px] text-slate-400">{items.length} of {allItems.length} {allItems.length === 1 ? "entry" : "entries"} · <button type="button" onClick={() => setQuery("")} className="link">Clear</button></p>}</div>}
        {allItems.length > 0 && !items.length && <p className="rounded-2xl px-6 py-10 text-center text-sm text-slate-400" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>Nothing in your notebook matches “{query.trim()}”.</p>}
        {!allItems.length && <div className="flex flex-col items-center rounded-2xl px-6 py-14 text-center" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}><p className="text-base font-semibold text-slate-100">Your active notebook is clear.</p><p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-400">Save a game or track a team to start a study. Completed game notes live in Team notes.</p><button type="button" onClick={onExplore} className="btn btn-primary mt-5">Find a team to study</button></div>}
        {[["team", "Teams I’m tracking"], ["game", "Games to study"]].map(([kind, title]) => {
            const rows = items.filter((item) => item.kind === kind);
            return rows.length > 0 && <div key={kind} className="mb-10">
                <h3 className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-slate-100">{title}<span className="text-[13px] font-medium tabular-nums text-slate-500">{rows.length}</span></h3>
                <div className="grid gap-3 lg:grid-cols-2">{rows.map((item) => {
                    const teams = kind === "game" ? gameTeams(item) : [];
                    return <article key={item.id} className={`card min-w-0 p-5 sm:p-6 ${kind === "game" ? "lg:col-span-2" : ""}`}>
                        <div className="flex items-start justify-between gap-4"><div className="min-w-0"><h4 className="text-[17px] font-semibold text-slate-100">{item.title}</h4><p className="mt-0.5 text-[13px] text-slate-500">{kind === "team" ? item.conference : formatDate(item.date)}</p></div><button type="button" onClick={() => remove(item.id)} aria-label={`Remove ${item.title} from notebook`} title="Remove from notebook" className="icon-btn h-8 w-8 hover:!text-negative"><Trash2 aria-hidden="true" size={15} strokeWidth={2} /></button></div>
                        {kind === "game" && <div className="mt-5 grid gap-8 lg:grid-cols-2"><div><FilmGameDetails game={{ ...item, away_team: teams[0], home_team: teams[1] }} showScores={false} /></div><div><p className="mb-3 text-[13px] font-medium text-slate-400">Worth a watch</p>{item.brief ? <EvidenceBrief brief={item.brief} showResults={false} limit={4} /> : <p className="text-[14px] leading-6 text-slate-400">{item.question}</p>}</div></div>}
                        {kind === "team" && <p className="mt-4 text-[14px] leading-6 text-slate-400">{item.question}</p>}
                        {item.study_prompts?.length > 0 && <div className="mt-5 space-y-2"><p className="text-[13px] font-medium text-slate-400">Saved study questions</p>{item.study_prompts.map((prompt) => <details key={prompt.id} className="disclosure inset-panel p-3.5"><summary className="!w-full text-[14px]">{prompt.title} <span className="font-normal text-slate-500">· {prompt.as_of}</span></summary><div><p className="mt-3 text-[14px] leading-6 text-slate-200">{prompt.question}</p><p className="mt-2 text-[13px] leading-5 text-slate-400">{prompt.observation}</p><dl className="mt-3 space-y-2">{prompt.facts.map((fact, index) => <div key={`${fact.label}-${index}`} className="text-[12px] leading-5"><dt className="text-slate-300">{fact.label}: {fact.value}</dt><dd className="text-slate-500">{fact.source}</dd></div>)}</dl><button type="button" onClick={() => update(item.id, { study_prompts: item.study_prompts.filter((entry) => entry.id !== prompt.id) })} className="btn btn-danger-ghost btn-sm -ml-3 mt-2">Remove this question</button></div></details>)}</div>}
                        {kind === "game" && <div className="mt-6 grid gap-4 lg:grid-cols-2">{teams.map((team) => <section key={team} aria-label={`Notes for ${team} in ${item.title}`}><label className="block text-[13px] font-semibold text-slate-200" htmlFor={`team-note-${item.id}-${team}`}>{team} notes</label><textarea id={`team-note-${item.id}-${team}`} aria-label={`${team} notes for ${item.title}`} rows={5} maxLength={8000} value={item.team_notes?.[team] || ""} onChange={(event) => update(item.id, { team_notes: { [team]: event.target.value } })} placeholder={`What should I remember about ${team}? Observations, matchups, timestamps…`} className={noteField} /></section>)}</div>}
                        {kind === "game" && item.ai_assessment && <div className="mt-6"><AiAssessmentCard record={item.ai_assessment} onChange={(record) => update(item.id, { ai_assessment: record })} onRemove={() => update(item.id, { ai_assessment: undefined })} /></div>}
                        {kind === "team"
                            ? <><label className="mt-5 block text-[13px] font-semibold text-slate-200" htmlFor={`note-${item.id}`}>What should I remember?</label><textarea id={`note-${item.id}`} rows={4} maxLength={8000} value={item.notes || ""} onChange={(event) => update(item.id, { notes: event.target.value })} className={noteField} /></>
                            : <Disclosure summary="Game-wide notes (optional)" className="mt-4 [&>summary]:text-[13px]" contentClassName="mt-1" open={Boolean(item.notes) || undefined}><label className="sr-only" htmlFor={`note-${item.id}`}>Game-wide notes for {item.title}</label><textarea id={`note-${item.id}`} rows={3} maxLength={8000} value={item.notes || ""} onChange={(event) => update(item.id, { notes: event.target.value })} className={noteField} /></Disclosure>}
                        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                            <label className="flex items-center gap-2.5 text-[13px] text-slate-400">My read <Select size="sm" aria-label={`Scouting read for ${item.title}`} value={item.confidence} onChange={(event) => update(item.id, { confidence: event.target.value })}>{READS.map((value) => <option key={value}>{value}</option>)}</Select></label>
                            {kind === "game" && <label className="flex cursor-pointer items-center gap-2 text-[13px] text-slate-300"><input type="checkbox" checked={false} onChange={(event) => update(item.id, { watched: event.target.checked })} className="h-4 w-4" />Studied · move to Team notes</label>}
                            {kind === "team" && <Link to={`/teams/${encodeURIComponent(item.team)}/analytics`} className="inline-flex items-center gap-0.5 text-[13px] font-medium text-accent">Team analytics<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></Link>}
                        </div>
                    </article>;
                })}</div>
            </div>;
        })}
    </section>;
}
