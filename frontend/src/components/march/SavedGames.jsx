import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownUp, ChevronRight, Eye, Trash2 } from "lucide-react";
import { formatDate } from "../../lib/api";
import { activeNotebook, gameTeams, notebookEntryMatches } from "../../lib/marchNotebook";
import { FilmGameDetails } from "./StudyCards";
import EvidenceBrief from "./EvidenceBrief";
import { SearchField, SectionHeading, Segmented } from "../ui";
import { sortSaved } from "../../lib/gameSort";

const SORTS = [["marquee", "Marquee"], ["date", "Date"], ["team", "Team"]];

// Saved film assignments and tracked teams. A game leaves this list when it is marked watched.
export default function SavedGames({ entries, update, remove, onExplore, onWatched }) {
    const [query, setQuery] = useState("");
    const [sort, setSort] = useState("marquee");
    const [reverse, setReverse] = useState(false);
    const allItems = Object.values(activeNotebook(entries));
    const items = sortSaved(allItems.filter((item) => notebookEntryMatches(item, query)), sort, reverse);
    const watched = Object.values(entries).filter((item) => item.kind === "game" && item.watched).length;
    const markWatched = (item) => update(item.id, { watched: true, watched_at: new Date().toISOString() });
    return <section aria-label="Saved games">
        <SectionHeading title="Saved games"
            action={watched > 0 ? <button type="button" onClick={onWatched} className="inline-flex h-8 items-center gap-0.5 text-sm font-medium text-accent hover:text-accent-hover">{watched} watched<ChevronRight aria-hidden="true" size={16} strokeWidth={2} /></button> : null} />
        {allItems.length > 0 && <div className="mb-5 flex flex-wrap items-center gap-3"><SearchField aria-label="Search saved games" value={query} onChange={setQuery} placeholder="Search teams or conferences" className="w-full sm:max-w-sm" />{query.trim() && <p role="status" className="text-[13px] text-slate-400">{items.length} of {allItems.length} · <button type="button" onClick={() => setQuery("")} className="link">Clear</button></p>}
            <div className="flex items-center gap-2 sm:ml-auto">
                <Segmented size="sm" label="Sort saved games" value={sort} onChange={setSort} options={SORTS} />
                <button type="button" onClick={() => setReverse((value) => !value)} aria-pressed={reverse} aria-label="Reverse sort order" title="Reverse sort order" className={`icon-btn h-8 w-8 ${reverse ? "!text-accent" : ""}`}><ArrowDownUp aria-hidden="true" size={15} strokeWidth={2} /></button>
            </div></div>}
        {allItems.length > 0 && !items.length && <p className="rounded-2xl px-6 py-10 text-center text-sm text-slate-400" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>Nothing saved matches “{query.trim()}”.</p>}
        {!allItems.length && <div className="flex flex-col items-center rounded-2xl px-6 py-14 text-center" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}><p className="text-base font-semibold text-slate-100">No saved games right now.</p><p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-400">Save a film assignment or track a team to see it here. Games you’ve watched are in the Watched list.</p><button type="button" onClick={onExplore} className="btn btn-primary mt-5">Find a team to study</button></div>}
        {[["game", "Games to watch"], ["team", "Teams I’m tracking"]].map(([kind, title]) => {
            const rows = items.filter((item) => item.kind === kind);
            return rows.length > 0 && <div key={kind} className="mb-10">
                <h3 className="mb-3 flex items-center gap-2 text-[15px] font-semibold text-slate-100">{title}<span className="text-[13px] font-medium tabular-nums text-slate-500">{rows.length}</span></h3>
                <div className="grid gap-3 lg:grid-cols-2">{rows.map((item) => {
                    const teams = kind === "game" ? gameTeams(item) : [];
                    return <article key={item.id} className={`card min-w-0 p-5 sm:p-6 ${kind === "game" ? "lg:col-span-2" : ""}`}>
                        <div className="flex items-start justify-between gap-4"><div className="min-w-0"><h4 className="text-[17px] font-semibold text-slate-100">{item.title}</h4><p className="mt-0.5 text-[13px] text-slate-500">{kind === "team" ? item.conference : formatDate(item.date)}</p></div><button type="button" onClick={() => remove(item.id)} aria-label={`Remove ${item.title} from saved games`} title="Remove" className="icon-btn h-8 w-8 hover:!text-negative"><Trash2 aria-hidden="true" size={15} strokeWidth={2} /></button></div>
                        {kind === "game" && <div className="mt-5 grid gap-8 lg:grid-cols-2"><div><FilmGameDetails game={{ ...item, away_team: teams[0], home_team: teams[1] }} showScores={false} /></div><div><p className="mb-3 text-[13px] font-medium text-slate-400">Worth a watch</p>{item.brief ? <EvidenceBrief brief={item.brief} showResults={false} limit={4} /> : <p className="text-[14px] leading-6 text-slate-400">{item.question}</p>}</div></div>}
                        {kind === "team" && <p className="mt-4 text-[14px] leading-6 text-slate-400">{item.question}</p>}
                        {item.study_prompts?.length > 0 && <div className="mt-5 space-y-2"><p className="text-[13px] font-medium text-slate-400">Saved study questions</p>{item.study_prompts.map((prompt) => <details key={prompt.id} className="disclosure inset-panel p-3.5"><summary className="!w-full text-[14px]">{prompt.title} <span className="font-normal text-slate-500">· {prompt.as_of}</span></summary><div><p className="mt-3 text-[14px] leading-6 text-slate-200">{prompt.question}</p><p className="mt-2 text-[13px] leading-5 text-slate-400">{prompt.observation}</p><dl className="mt-3 space-y-2">{prompt.facts.map((fact, index) => <div key={`${fact.label}-${index}`} className="text-[12px] leading-5"><dt className="text-slate-300">{fact.label}: {fact.value}</dt><dd className="text-slate-500">{fact.source}</dd></div>)}</dl><button type="button" onClick={() => update(item.id, { study_prompts: item.study_prompts.filter((entry) => entry.id !== prompt.id) })} className="btn btn-danger-ghost btn-sm -ml-3 mt-2">Remove this question</button></div></details>)}</div>}
                        <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
                            {kind === "game" && <button type="button" onClick={() => markWatched(item)} className="btn btn-primary btn-sm"><Eye aria-hidden="true" size={15} strokeWidth={2} />Watched</button>}
                            {kind === "team" && <Link to={`/teams/${encodeURIComponent(item.team)}/analytics`} className="inline-flex items-center gap-0.5 text-[13px] font-medium text-accent">Team analytics<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></Link>}
                        </div>
                    </article>;
                })}</div>
            </div>;
        })}
    </section>;
}
