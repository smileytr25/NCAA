import { useState } from "react";
import { ChevronRight, Undo2 } from "lucide-react";
import { formatDate } from "../../lib/api";
import { aggregateTeamNotes, matchesNotebookSearch } from "../../lib/marchNotebook";
import { SearchField, SectionHeading } from "../ui";
import { noteField } from "./StudyNotebook";
import AiAssessmentCard from "../companion/AiAssessmentCard";

export default function TeamNotes({ entries, update, onNotebook }) {
    const [query, setQuery] = useState("");
    const allTeams = aggregateTeamNotes(entries);
    const searching = Boolean(query.trim());
    const teams = allTeams.filter(({ team, games }) => matchesNotebookSearch(query, team, games.map((game) => game.opponent)));
    return <section aria-label="Team notes">
        <SectionHeading title="Team notes" caption="Completed film studies, grouped by team and game. Edit each team’s notes here, or return a game to the active notebook." />
        {allTeams.length > 0 && <div className="mb-5 flex flex-wrap items-center gap-3"><SearchField aria-label="Search team notes" value={query} onChange={setQuery} placeholder="Search a team or opponent" className="w-full sm:max-w-sm" />{searching && <p role="status" className="text-[13px] text-slate-400">{teams.length} of {allTeams.length} {allTeams.length === 1 ? "team" : "teams"} · <button type="button" onClick={() => setQuery("")} className="link">Clear</button></p>}</div>}
        {allTeams.length > 0 && !teams.length && <p className="rounded-2xl px-6 py-10 text-center text-sm text-slate-400" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>No team notes match “{query.trim()}”.</p>}
        {!allTeams.length && <div className="flex flex-col items-center rounded-2xl px-6 py-12 text-center text-sm leading-6 text-slate-400" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>Mark a notebook game studied to collect its team notes here.<button type="button" onClick={onNotebook} className="btn btn-secondary btn-sm mt-4">Open notebook<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></button></div>}
        {teams.length > 0 && <div className="card list overflow-hidden">{teams.map(({ team, games }) => <details key={team} open={searching || undefined} className="disclosure list-row block py-0">
            <summary className="!w-full py-4 text-[15px] !font-semibold !text-slate-100"><ChevronRight aria-hidden="true" size={16} strokeWidth={2} className="disclosure-chevron" />{team}<span className="ml-auto text-[13px] font-normal tabular-nums text-slate-500">{games.length} {games.length === 1 ? "game" : "games"}</span></summary>
            <div className="space-y-3 pb-5 pl-6">{games.map((game) => <details key={game.id} className="disclosure inset-panel p-4">
                <summary className="!w-full text-[14px]"><ChevronRight aria-hidden="true" size={15} strokeWidth={2} className="disclosure-chevron" />vs {game.opponent}<span className="font-normal text-slate-500">· {formatDate(game.date)}</span></summary>
                <div>
                    <p className="mt-3"><span className="tag">{game.confidence}</span></p>
                    <label className="mt-4 block text-[13px] font-semibold text-slate-200" htmlFor={`archive-${team}-${game.id}`}>{team} notes</label>
                    <textarea id={`archive-${team}-${game.id}`} aria-label={`${team} archived notes for ${game.title}`} rows={5} maxLength={8000} value={game.notes} onChange={(event) => update(game.id, { team_notes: { [team]: event.target.value } })} placeholder={`No notes recorded for ${team} yet.`} className={noteField} />
                    {game.aiAssessment && <div className="mt-5"><AiAssessmentCard record={game.aiAssessment} team={team} onChange={(record) => update(game.id, { ai_assessment: record })} onRemove={() => update(game.id, { ai_assessment: undefined })} /></div>}
                    {game.sharedNotes && <div className="mt-4"><p className="text-[12px] font-medium text-slate-500">Game-wide notes</p><p className="mt-1 whitespace-pre-wrap text-[14px] leading-6 text-slate-300">{game.sharedNotes}</p></div>}
                    <button type="button" onClick={() => update(game.id, { watched: false })} className="btn btn-ghost btn-sm -ml-3 mt-3"><Undo2 aria-hidden="true" size={14} strokeWidth={2} />Return game to notebook</button>
                </div>
            </details>)}</div>
        </details>)}</div>}
    </section>;
}
