import { formatDate } from "../../lib/api";
import { aggregateTeamNotes } from "../../lib/marchNotebook";
import { SectionHeading } from "../ui";
import { noteField } from "./StudyNotebook";

export default function TeamNotes({ entries, update, onNotebook }) {
    const teams = aggregateTeamNotes(entries);
    return <section aria-label="Team notes">
        <SectionHeading title="Your evidence, team by team." caption="Completed film studies, grouped by team and game. Edit each team’s notes here, or return a game to the active notebook." />
        {!teams.length && <div className="rounded-2xl border border-dashed border-accent/30 p-8 text-sm leading-6 text-slate-400">Mark a notebook game studied to collect its team notes here.<button type="button" onClick={onNotebook} className="ml-2 font-semibold text-accent">Open notebook →</button></div>}
        <div className="space-y-4">{teams.map(({ team, games }) => <details key={team} className="rounded-2xl border border-white/10 bg-surface p-5 sm:p-6">
            <summary className="cursor-pointer font-semibold text-white">{team}<span className="ml-3 text-xs font-normal text-slate-400">{games.length} {games.length === 1 ? "game" : "games"}</span></summary>
            <div className="mt-5 space-y-4">{games.map((game) => <details key={game.id} className="rounded-xl border border-white/10 bg-canvas/40 p-4">
                <summary className="cursor-pointer text-sm text-slate-200">vs {game.opponent} · {formatDate(game.date)}</summary>
                <p className="mt-3 text-xs text-slate-500">{game.confidence}</p>
                <label className="mt-4 block text-xs font-semibold text-accent" htmlFor={`archive-${team}-${game.id}`}>{team} notes</label>
                <textarea id={`archive-${team}-${game.id}`} aria-label={`${team} archived notes for ${game.title}`} rows={5} maxLength={8000} value={game.notes} onChange={(event) => update(game.id, { team_notes: { [team]: event.target.value } })} placeholder={`No notes recorded for ${team} yet.`} className={noteField} />
                {game.sharedNotes && <div className="mt-4 border-l-2 border-white/15 pl-3"><p className="text-[10px] font-semibold uppercase tracking-widest text-slate-500">Game-wide notes</p><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-300">{game.sharedNotes}</p></div>}
                <button type="button" onClick={() => update(game.id, { watched: false })} className="mt-4 text-xs font-semibold text-accent">Return game to notebook →</button>
            </details>)}</div>
        </details>)}</div>
    </section>;
}
