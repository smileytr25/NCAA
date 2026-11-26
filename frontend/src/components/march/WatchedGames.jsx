import { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, ChevronRight, Undo2 } from "lucide-react";
import { formatDate } from "../../lib/api";
import { gameTeams, matchesNotebookSearch, watchedGames } from "../../lib/marchNotebook";
import { SearchField, SectionHeading } from "../ui";

// Games marked watched in Saved games, newest first. Each links to its box score and booklet page.
export default function WatchedGames({ entries, update, onSaved }) {
    const [query, setQuery] = useState("");
    const all = watchedGames(entries);
    const games = all.filter((game) => matchesNotebookSearch(query, game.title, ...gameTeams(game)));
    return <section aria-label="Watched games">
        <SectionHeading title="Watched" caption="Games you’ve marked watched. Each finished game’s report is in the booklet, built automatically." />
        {all.length > 0 && <div className="mb-5 flex flex-wrap items-center gap-3"><SearchField aria-label="Search watched games" value={query} onChange={setQuery} placeholder="Search a team" className="w-full sm:max-w-sm" />{query.trim() && <p role="status" className="text-[13px] text-slate-400">{games.length} of {all.length} · <button type="button" onClick={() => setQuery("")} className="link">Clear</button></p>}</div>}
        {all.length > 0 && !games.length && <p className="rounded-2xl px-6 py-10 text-center text-sm text-slate-400" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>No watched games match “{query.trim()}”.</p>}
        {!all.length && <div className="flex flex-col items-center rounded-2xl px-6 py-12 text-center text-sm leading-6 text-slate-400" style={{ boxShadow: "inset 0 0 0 1px var(--color-line)" }}>Mark a saved game watched to list it here.<button type="button" onClick={onSaved} className="btn btn-secondary btn-sm mt-4">Open saved games<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></button></div>}
        {games.length > 0 && <div className="card list overflow-hidden">{games.map((game) => {
            const teams = gameTeams(game);
            return <div key={game.id} className="list-row flex flex-wrap items-center gap-x-4 gap-y-2 py-3.5">
                <div className="min-w-0 flex-1"><p className="truncate text-[15px] font-semibold text-slate-100">{teams.join(" vs ")}</p><p className="text-[13px] text-slate-500">{formatDate(game.date)}{game.watched_at ? ` · watched ${formatDate(game.watched_at.slice(0, 10))}` : ""}</p></div>
                <div className="flex flex-wrap items-center gap-1.5">
                    {game.gameid && <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="btn btn-ghost btn-sm px-2.5">Box score</Link>}
                    {teams[1] && <Link to={`/booklet?team=${encodeURIComponent(teams[1])}`} className="btn btn-ghost btn-sm px-2.5"><BookOpen aria-hidden="true" size={14} strokeWidth={2} />Booklet</Link>}
                    <button type="button" onClick={() => update(game.id, { watched: false, watched_at: undefined })} className="btn btn-ghost btn-sm px-2.5"><Undo2 aria-hidden="true" size={14} strokeWidth={2} />Back to saved</button>
                </div>
            </div>;
        })}</div>}
    </section>;
}
