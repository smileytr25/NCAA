import { useEffect, useMemo, useRef, useState } from "react";
import { useApi } from "../hooks/useApi";
import { formatDate } from "../lib/api";
import { activeNotebook, availableFilm, gameEntry, gameId, readDiscardedFilms, readNotebook, refreshNotebook, teamEntry, updateNotebookEntry } from "../lib/marchNotebook";
import { DataState, PageShell } from "../components/ui";
import { FilmStudyCard, TeamStudyCard } from "../components/march/StudyCards";
import TeamNotes from "../components/march/TeamNotes";
import StudyNotebook from "../components/march/StudyNotebook";
import TrapezoidPanel from "../components/march/TrapezoidPanel";
import { searchLabTeams } from "../lib/marchTeams";
import { hydrateFilm, selectFilmQueue, selectTeamQueue } from "../lib/marchQueue";
import { DEFAULT_TRAPEZOID } from "../lib/trapezoid";

const field = "rounded-lg border border-white/15 bg-surface px-3 py-2.5 text-sm text-slate-200";
const tabs = [["radar", "01", "Team radar"], ["trapezoid", "02", "Trapezoid"], ["film", "03", "Film room"], ["notebook", "04", "My notebook"], ["team-notes", "05", "Team notes"]];

function LabContent({ data, refreshing, dataError, onRefresh }) {
    const storageKey = `courtside-march-notebook:${data.season}`;
    const [entries, setEntries] = useState(() => readNotebook(storageKey));
    const discardKey = `courtside-march-discarded:${data.season}`;
    const [discardedIds, setDiscardedIds] = useState(() => readDiscardedFilms(discardKey));
    const teamDiscardKey = `courtside-march-discarded-teams:${data.season}`;
    const [discardedTeamIds, setDiscardedTeamIds] = useState(() => readDiscardedFilms(teamDiscardKey, "team"));
    const entriesRef = useRef(entries);
    const discardedRef = useRef(discardedIds);
    const discardedTeamsRef = useRef(discardedTeamIds);
    const [discardError, setDiscardError] = useState(false);
    const [studyMessage, setStudyMessage] = useState("");
    const [storageError, setStorageError] = useState(false);
    const [tab, setTab] = useState("radar");
    const [teamFilter, setTeamFilter] = useState("");
    const [query, setQuery] = useState("");
    const [showScores, setShowScores] = useState(false);
    const [limit, setLimit] = useState(8);
    const [trapConfig, setTrapConfig] = useState({ ...DEFAULT_TRAPEZOID });
    const [inspectedTeam, setInspectedTeam] = useState("");
    const commit = (change) => {
        const next = change({ ...readNotebook(storageKey), ...entriesRef.current });
        entriesRef.current = next;
        setEntries(next);
        try { localStorage.setItem(storageKey, JSON.stringify(next)); setStorageError(false); }
        catch { setStorageError(true); }
    };
    const save = (entry) => commit((current) => current[entry.id] ? current : { ...current, [entry.id]: entry });
    const discardItem = (id, kind) => {
        const isTeam = kind === "team";
        const key = isTeam ? teamDiscardKey : discardKey;
        const ref = isTeam ? discardedTeamsRef : discardedRef;
        // Merge disk state too, so rapid choices and other tabs cannot
        // overwrite an earlier discard with an older render's selection.
        const next = [...new Set([...readDiscardedFilms(key, kind), ...ref.current, id])];
        ref.current = next;
        (isTeam ? setDiscardedTeamIds : setDiscardedIds)(next);
        try { localStorage.setItem(key, JSON.stringify(next)); setDiscardError(false); }
        catch { setDiscardError(true); }
    };
    const discard = (game) => discardItem(gameEntry(game).id, "game");
    const discardTeam = (team) => discardItem(teamEntry(team).id, "team");
    const update = (id, changes) => {
        commit((current) => updateNotebookEntry(current, id, changes));
        if (changes.watched === true) setStudyMessage("Game moved to Team notes. Your notes are saved under each team.");
        else if (changes.watched === false) setStudyMessage("Game returned to your active notebook.");
    };
    const remove = (id) => commit((current) => Object.fromEntries(Object.entries(current).filter(([key]) => key !== id)));
    useEffect(() => {
        const sync = (event) => {
            if (event.storageArea !== localStorage) return;
            if (!event.key || event.key === storageKey) {
                const next = readNotebook(storageKey);
                entriesRef.current = next;
                setEntries(next);
            }
            for (const [key, kind, ref, setter] of [[discardKey, "game", discardedRef, setDiscardedIds], [teamDiscardKey, "team", discardedTeamsRef, setDiscardedTeamIds]]) {
                if (event.key && event.key !== key) continue;
                const next = readDiscardedFilms(key, kind);
                ref.current = next;
                setter(next);
            }
        };
        window.addEventListener("storage", sync);
        return () => window.removeEventListener("storage", sync);
    }, [storageKey, discardKey, teamDiscardKey]);
    const searchingTeams = Boolean(query.trim());
    const teamQueue = useMemo(() => selectTeamQueue(data, entries, discardedTeamIds), [data, entries, discardedTeamIds]);
    const radar = searchingTeams ? searchLabTeams(data, query).filter((team) => !entries[teamEntry(team).id] && !discardedTeamIds.includes(teamEntry(team).id)) : teamQueue;
    const [filmQuery, setFilmQuery] = useState("");
    useEffect(() => {
        const timer = setTimeout(() => setFilmQuery(query.trim()), 250);
        return () => clearTimeout(timer);
    }, [query]);
    const searchingFilm = tab === "film" && Boolean(query.trim() || teamFilter);
    const { data: filmData, loading: filmLoading, error: filmError } = useApi(
        searchingFilm ? "/march-lab" : null, { film_search: filmQuery, film_team: teamFilter });
    const waitingForFilm = searchingFilm && (filmLoading || filmQuery !== query.trim());
    const curatedGames = useMemo(() => selectFilmQueue(data, entries, discardedIds).map((game) => hydrateFilm(game, data)), [data, entries, discardedIds]);
    const film = searchingFilm ? availableFilm(filmData?.film_search_results || [], entries, discardedIds) : curatedGames;
    const notebookGames = useMemo(() => [...data.games, ...(data.film_candidates || [])]
        .filter((game) => entries[gameId(game)]).map((game) => hydrateFilm(game, data)), [data, entries]);
    const activeCount = Object.keys(activeNotebook(entries)).length;
    const watched = Object.values(entries).filter((entry) => entry.kind === "game" && entry.watched).length;
    const switchTab = (next) => { setTab(next); setQuery(""); setLimit(8); };
    const studyTeam = (team) => { switchTab("film"); setTeamFilter(team); };
    const inspectTrapezoid = (team) => { setInspectedTeam(team); switchTab("trapezoid"); };
    const firstUnwatched = curatedGames[0];

    return <>
        <section className="march-hero relative mb-7 overflow-hidden rounded-3xl border border-accent/20 bg-surface p-6 sm:p-9 lg:p-11">
            <div className="relative grid gap-8 lg:grid-cols-[1.2fr_0.8fr] lg:gap-14">
                <div><div className="mb-5 flex flex-wrap gap-3 text-[10px] font-semibold uppercase tracking-[0.22em] text-accent"><span>March Lab / {data.season}</span><span className="text-slate-500">Through {formatDate(data.as_of)}</span></div><h1 className="max-w-xl text-4xl font-semibold leading-[1.05] tracking-tight text-white sm:text-6xl">Know them before<br /><span className="text-accent">everyone picks them.</span></h1><p className="mt-5 max-w-lg text-sm leading-7 text-slate-400">Find the teams hiding behind the headlines. Watch the games that test them. Keep the details you’ll wish you remembered on Selection Sunday.</p></div>
                <div className="flex flex-col justify-center border-t border-white/10 pt-6 lg:border-t-0 lg:border-l lg:pl-9 lg:pt-0"><p className="mb-5 text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-500">Your season-long edge</p>{[["01", "Scout the overlooked", "Follow a profile, not a famous jersey."], ["02", "Watch for something", "Turn a full game into a matchup lesson."], ["03", "Remember the evidence", "Bring observations to your bracket, not just vibes."]].map(([number, title, text]) => <div key={number} className="mb-4 flex gap-4 last:mb-0"><span className="pt-0.5 font-mono text-xs text-accent/70">{number}</span><div><h2 className="text-sm font-semibold text-white">{title}</h2><p className="mt-1 text-xs leading-5 text-slate-400">{text}</p></div></div>)}</div>
            </div>
            <div className="relative mt-8 grid grid-cols-3 divide-x divide-white/10 border-t border-white/10 pt-6">{[[teamQueue.length, "Radar leads"], [curatedGames.length, "Film assignments"], [watched, "Games studied"]].map(([value, label]) => <div key={label} className="pl-4 first:pl-0 sm:pl-6"><p className="text-2xl font-semibold tabular-nums text-white sm:text-3xl">{value.toString().padStart(2, "0")}</p><p className="mt-1 text-[9px] uppercase tracking-[0.12em] text-slate-500 sm:text-[10px]">{label}</p></div>)}</div>
        </section>
        <div className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-4"><nav aria-label="March Lab sections" className="flex flex-wrap gap-1 rounded-xl border border-white/10 bg-surface p-1">{tabs.map(([key, number, label]) => <button type="button" key={key} aria-pressed={tab === key} onClick={() => switchTab(key)} className={`rounded-lg px-3 py-2.5 text-xs font-semibold transition-colors sm:px-4 ${tab === key ? "bg-accent text-on-accent" : "text-slate-400 hover:text-white"}`}><span className="mr-2 opacity-60">{number}</span>{label}{key === "notebook" && activeCount ? ` (${activeCount})` : key === "team-notes" && watched ? ` (${watched})` : ""}</button>)}</nav><p className="text-[11px] text-slate-500">KP {data.kenpom_date ? formatDate(data.kenpom_date) : "unavailable"} · AP {data.poll_date ? formatDate(data.poll_date) : "unavailable"}</p></div>
        {studyMessage && <div role="status" className="mb-5 flex flex-wrap items-center gap-3 rounded-lg border border-accent/20 bg-accent/5 p-3 text-xs text-slate-300">{studyMessage}<button type="button" onClick={() => switchTab("team-notes")} className="font-semibold text-accent">Open Team notes →</button></div>}
        {storageError && <p role="alert" className="mb-5 rounded-lg border border-rose-400/30 p-3 text-sm text-rose-200">This browser could not save your notebook. Keep a copy of your notes before leaving.</p>}
        {discardError && <p role="alert" className="mb-5 rounded-lg border border-rose-400/30 p-3 text-sm text-rose-200">This browser could not save your discarded teams or games. They may return after reloading.</p>}
        {tab === "radar" && <section aria-labelledby="radar-title">
            <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><p className="mb-2 text-[10px] uppercase tracking-[0.2em] text-accent">Look past the obvious</p><h2 id="radar-title" className="text-2xl font-semibold tracking-tight text-white">The under-the-radar file.</h2><p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">Start with curated leads for the selected date: KenPom 16–100, outside the AP Top 25. Search to explore any team, including favorites and teams beyond the radar.</p></div></div>
            {firstUnwatched && <div className="mb-6 flex flex-col justify-between gap-4 rounded-2xl border border-accent/20 bg-accent/5 p-5 sm:flex-row sm:items-center"><div><p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-accent">Start with one game</p><h3 className="mt-1.5 text-sm font-semibold text-white">{firstUnwatched.away_team} vs {firstUnwatched.home_team} <span className="font-normal text-slate-400">· {formatDate(firstUnwatched.date)}</span></h3><p className="mt-1 max-w-2xl text-xs leading-5 text-slate-400">{firstUnwatched.brief?.summary}</p></div><button type="button" onClick={() => { switchTab("film"); setTeamFilter(""); }} className="shrink-0 rounded-lg bg-accent px-4 py-2.5 text-xs font-semibold text-on-accent">Open film room →</button></div>}
            <input aria-label="Search radar teams" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search every team or conference…" className={`${field} mb-5 w-full sm:max-w-sm`} />
            {searchingTeams && <div className="mb-5 flex items-center gap-4 text-xs text-slate-400"><p>{radar.length} {radar.length === 1 ? "team" : "teams"} found across the season</p><button type="button" onClick={() => setQuery("")} className="font-semibold text-accent">Back to curated teams ×</button></div>}
            <DataState empty={!radar.length ? searchingTeams ? "No teams match this search." : data.radar.length ? "You’ve saved or discarded all eligible radar leads through this date. Search for another team or study your notebook." : "No radar leads at this date yet. Same-season KenPom coverage is needed; try a later date as the season develops." : null}><div className="grid items-stretch gap-4 md:grid-cols-2 xl:grid-cols-3">{radar.map((team) => <TeamStudyCard key={team.team} team={team} saved={Boolean(entries[teamEntry(team).id])} onSave={save} onFilm={studyTeam} onTrapezoid={inspectTrapezoid} onDiscard={discardTeam} />)}</div></DataState>
        </section>}
        {tab === "trapezoid" && <TrapezoidPanel data={data} config={trapConfig} setConfig={setTrapConfig} initialTeam={inspectedTeam} entries={entries} onSave={save} onFilm={studyTeam} />}
        {tab === "film" && <section aria-labelledby="film-title">
            <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><p className="mb-2 text-[10px] uppercase tracking-[0.2em] text-accent">The rewind is the research</p><h2 id="film-title" className="text-2xl font-semibold tracking-tight text-white">Games worth your time.</h2><p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">Interesting teams against meaningful opposition. Compare their playing styles, KenPom profiles, and the numbers that stood out.</p></div><label className="flex shrink-0 cursor-pointer items-center gap-2 text-xs text-slate-300"><input type="checkbox" checked={showScores} onChange={(event) => setShowScores(event.target.checked)} className="h-4 w-4 accent-accent" />Show final scores & game stats</label></div>
            <div className="mb-3 flex flex-wrap gap-3"><input aria-label="Search film matchups" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(8); }} placeholder="Search every game by team, matchup or date…" className={`${field} min-w-0 flex-1 sm:max-w-xs`} />{teamFilter && <button type="button" onClick={() => setTeamFilter("")} className="rounded-lg border border-accent/30 px-3 py-2 text-xs text-accent">{teamFilter} ×</button>}</div>
            {searchingFilm && <button type="button" onClick={() => { setQuery(""); setTeamFilter(""); setLimit(8); }} className="mb-3 text-xs font-semibold text-accent">Back to curated games ×</button>}
            <div className="mb-4 flex flex-wrap items-center gap-3"><button type="button" onClick={onRefresh} disabled={refreshing} className="rounded-lg border border-white/15 px-3 py-2 text-xs font-semibold text-accent disabled:opacity-50">{refreshing ? "Loading new games…" : "Refresh available games"}</button>{data.queue_version !== 3 && <p className="text-xs text-amber-200">The loaded list needs an update to include season reserves.</p>}{dataError && <p role="alert" className="text-xs text-rose-200">Games could not refresh. Try again when the data service is available.</p>}</div>
            <p className="mb-6 text-xs leading-5 text-slate-500">{waitingForFilm ? "Searching this season…" : `${film.length} ${searchingFilm ? "games found across the season" : "available picks"}`} · “Find replay” searches YouTube for the exact matchup and date. Full-game availability is not verified.</p>
            <DataState loading={waitingForFilm} error={searchingFilm ? filmError : null} empty={!film.length ? searchingFilm ? "No available games match this search at the selected date. Try another team or matchup." : data.games.length ? "No unsaved games remain in the loaded pool through this date. Refresh for new results, search the season, or revisit your notes." : (data.completed_games ? "No available games remain in this loaded list. Refresh available games to update the season pool." : "No completed games are available through this date. Refresh for new results or choose a later date.") : null}><div className="grid gap-5">{film.slice(0, limit).map((game, index) => <FilmStudyCard key={`${game.date}-${game.gameid}`} game={game} index={index} showScores={showScores} saved={Boolean(entries[gameEntry(game).id])} watched={entries[gameEntry(game).id]?.watched} onSave={save} onDiscard={discard} />)}</div>{film.length > limit && <button type="button" onClick={() => setLimit((value) => value + 8)} className="mt-6 w-full rounded-lg border border-white/15 px-3 py-3 text-xs font-semibold text-slate-300 hover:text-accent">Load more assignments ({film.length - limit} remaining)</button>}</DataState>
        </section>}
        {tab === "notebook" && <StudyNotebook entries={refreshNotebook(entries, [...notebookGames, ...(filmData?.film_search_results || [])], data.game_watch || [])} update={update} remove={remove} onExplore={() => switchTab("radar")} onTeamNotes={() => switchTab("team-notes")} />}
        {tab === "team-notes" && <TeamNotes entries={entries} update={update} onNotebook={() => switchTab("notebook")} />}
        <details className="mt-10 border-t border-white/10 pt-5 text-xs leading-6 text-slate-500"><summary className="cursor-pointer text-slate-400">How the study list is built</summary><div className="mt-4 grid gap-4 sm:grid-cols-2">
            <p>Radar uses same-season KenPom ranks 16–100 and excludes the AP Top 25. Without a same-season AP poll, visibility is unknown. Ordering starts at 101 minus KenPom rank, adds 8 per win over a current Top-75 opponent, 2 per road win (up to five), 3 per favorable four-factor trait (3+ team games and 8+ comparison teams), and 16 outside the five major conferences. Up to three teams per conference appear, with nine places reserved for teams outside the major conferences when available. Those leads appear first. Saving or discarding a team brings in the next eligible lead, up to 18 at a time. This is an editorial study order, not a tournament probability or a field projection.</p>
            <p>Film prioritizes radar involvement (+30), two Top-100 teams (+20), a winner ranked at least 25 places below its opponent (+18), a close finish (up to +12), a tempo gap of at least five (+10), neutral floors (+5), opponent strength (up to +10), measured game-factor learning opportunities (up to +15), and earlier comparison samples (up to +4). The default list keeps up to 36 unsaved games. Curated picks come first, followed by other completed season games. Each team is initially limited to four appearances, then the limit relaxes to fill open places; saving or discarding a game finds the next eligible replacement. Discarded games stay hidden in this browser for the season. Search covers all completed games through the selected date. Rankings are current at the selected cutoff, even for an earlier game. Finals and box scores come from this season through that date; ESPN fills gaps until canonical scores arrive.</p>
            <p>Notable numbers are selected from 19 shooting, passing, possession, rebounding, foul, steal, and block rates. Both high and low extremes matter. Short samples receive less weight; published percentiles require three team games and eight comparison teams. Raw box-score traits are not adjusted for opponent strength. Rating and poll dates may lag the selected date; early-season leads need more evidence.</p>
            <p>Playing-style labels describe observed pace, shot mix, and statistical tendencies. They do not identify a specific offensive or defensive scheme. The Trapezoid reference does not change game ordering. A regular-season result does not establish March eligibility, health, a seed, or replay availability. Your notebook and discarded teams and games stay in this browser for {data.season}; clearing browser storage removes it.</p>
        </div></details>
    </>;
}

export default function MarchLab() {
    const { data, loading, refreshing, error, refresh } = useApi("/march-lab");
    const upgraded = useRef("");
    useEffect(() => {
        const key = data ? `${data.season}:${data.as_of}` : "";
        if (data && data.queue_version !== 3 && !loading && !refreshing && upgraded.current !== key) {
            upgraded.current = key;
            refresh();
        }
    }, [data, loading, refreshing, refresh]);
    return <PageShell>{data && error && <p role="status" className="mb-5 rounded-lg border border-amber-400/30 p-3 text-sm text-amber-200">The latest data could not load. You can keep reviewing these picks; your choices are saved in this browser.</p>}
        {!data && error ? <div role="alert" className="rounded-xl border border-rose-400/30 p-6 text-sm text-rose-200"><p>{error}</p><button type="button" onClick={refresh} className="mt-4 font-semibold text-accent">Retry loading March Lab →</button></div> : <DataState loading={loading && !data}>{data && <LabContent key={data.season} data={data} refreshing={Boolean(refreshing || loading)} dataError={error} onRefresh={refresh} />}</DataState>}
    </PageShell>;
}
