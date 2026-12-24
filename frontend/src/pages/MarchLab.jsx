import { useEffect, useMemo, useRef, useState } from "react";
import { formatDate } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { NOTEBOOK_CHANGED, activeNotebook, availableFilm, gameEntry, gameId, readDiscardedFilms, readNotebook, refreshNotebook, updateNotebookEntry } from "../lib/marchNotebook";
import { ChevronRight, CircleAlert, Info, RefreshCw } from "lucide-react";
import { DataState, EmptyState, ErrorState, Metric, PageShell, SearchField, SkeletonCards, PageHeading, StatGrid, Tabs } from "../components/ui";
import { FilmStudyCard } from "../components/march/StudyCards";
import SavedGames from "../components/march/SavedGames";
import WatchedGames from "../components/march/WatchedGames";
import TrapezoidPanel from "../components/march/TrapezoidPanel";
import { hydrateFilm, selectFilmQueue } from "../lib/marchQueue";
import { pushNotebook } from "../lib/notebookSync";
import { DEFAULT_TRAPEZOID } from "../lib/trapezoid";

const tabs = [["trapezoid", "Trapezoid"], ["film", "Film room"], ["saved", "Saved games"], ["watched", "Watched"]];

function LabContent({ data, refreshing, dataError, onRefresh }) {
    const storageKey = `courtside-march-notebook:${data.season}`;
    const [entries, setEntries] = useState(() => readNotebook(storageKey));
    const discardKey = `courtside-march-discarded:${data.season}`;
    const [discardedIds, setDiscardedIds] = useState(() => readDiscardedFilms(discardKey));
    const entriesRef = useRef(entries);
    const discardedRef = useRef(discardedIds);
    const [discardError, setDiscardError] = useState(false);
    const [studyMessage, setStudyMessage] = useState("");
    const [storageError, setStorageError] = useState(false);
    const [tab, setTab] = useState("trapezoid");
    const [teamFilter, setTeamFilter] = useState("");
    const [query, setQuery] = useState("");
    const [showScores, setShowScores] = useState(false);
    const [limit, setLimit] = useState(8);
    const [trapConfig, setTrapConfig] = useState({ ...DEFAULT_TRAPEZOID });
    const commit = (change) => {
        const next = change({ ...readNotebook(storageKey), ...entriesRef.current });
        entriesRef.current = next;
        setEntries(next);
        try { localStorage.setItem(storageKey, JSON.stringify(next)); setStorageError(false); }
        catch { setStorageError(true); }
        pushNotebook(data.season, next);  // The TV app lists saved games from the server's copy.
    };
    const save = (entry) => commit((current) => current[entry.id] ? current : { ...current, [entry.id]: entry });
    const discard = (game) => {
        // Merge disk state too, so rapid choices and other tabs cannot
        // overwrite an earlier discard with an older render's selection.
        const next = [...new Set([...readDiscardedFilms(discardKey), ...discardedRef.current, gameEntry(game).id])];
        discardedRef.current = next;
        setDiscardedIds(next);
        try { localStorage.setItem(discardKey, JSON.stringify(next)); setDiscardError(false); }
        catch { setDiscardError(true); }
        pushNotebook(data.season);  // The TV's Film room skips discarded games too.
    };
    const update = (id, changes) => {
        commit((current) => updateNotebookEntry(current, id, changes));
        if (changes.watched === true) setStudyMessage("Game moved to Watched.");
        else if (changes.watched === false) setStudyMessage("Game moved back to Saved games.");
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
            if (!event.key || event.key === discardKey) {
                const next = readDiscardedFilms(discardKey);
                discardedRef.current = next;
                setDiscardedIds(next);
            }
        };
        // Same-tab saves from the Pivot companion, which lives outside March Lab, and the TV's choices
        // (lib/notebookSync.js), which can discard film too.
        const companionSave = (event) => {
            if (event.detail?.key !== storageKey) return;
            const next = readNotebook(storageKey);
            entriesRef.current = next;
            setEntries(next);
            if (event.detail.discards) {
                const gone = readDiscardedFilms(discardKey);
                discardedRef.current = gone;
                setDiscardedIds(gone);
            }
        };
        window.addEventListener("storage", sync);
        window.addEventListener(NOTEBOOK_CHANGED, companionSave);
        return () => { window.removeEventListener("storage", sync); window.removeEventListener(NOTEBOOK_CHANGED, companionSave); };
    }, [storageKey, discardKey]);
    useEffect(() => {
        if (!studyMessage) return;
        const timer = setTimeout(() => setStudyMessage(""), 4000);
        return () => clearTimeout(timer);
    }, [studyMessage]);
    const [filmQuery, setFilmQuery] = useState("");
    useEffect(() => {
        const timer = setTimeout(() => setFilmQuery(query.trim()), 250);
        return () => clearTimeout(timer);
    }, [query]);
    const searchingFilm = tab === "film" && Boolean(query.trim() || teamFilter);
    const { data: filmData, loading: filmLoading, error: filmError, refresh: refreshFilm } = useApi(
        searchingFilm && filmQuery === query.trim() ? "/march-lab" : null, { film_search: filmQuery, film_team: teamFilter });
    const waitingForFilm = searchingFilm && (filmLoading || filmQuery !== query.trim());
    const curatedGames = useMemo(() => selectFilmQueue(data, entries, discardedIds).map((game) => hydrateFilm(game, data)), [data, entries, discardedIds]);
    const matches = filmData?.film_search_results || [];
    const film = searchingFilm ? availableFilm(matches, entries, discardedIds, { curated: false }) : curatedGames;
    const excluded = matches.length - film.length;
    const notebookGames = useMemo(() => [...data.games, ...(data.film_candidates || [])]
        .filter((game) => entries[gameId(game)]).map((game) => hydrateFilm(game, data)), [data, entries]);
    const activeCount = Object.keys(activeNotebook(entries)).length;
    const watched = Object.values(entries).filter((entry) => entry.kind === "game" && entry.watched).length;
    const switchTab = (next) => { setTab(next); setQuery(""); setLimit(8); };
    const studyTeam = (team) => { switchTab("film"); setTeamFilter(team); };

    return <>
        <header className="page-banner mb-8">
            <p className="eyebrow mb-2">March Lab · {data.season}</p>
            <h1 className="max-w-3xl text-[2rem] font-semibold leading-[1.08] tracking-[-0.025em] text-slate-100 sm:text-[2.75rem]">Study the teams behind the tournament field</h1>
            <p className="mt-3 max-w-2xl text-[15px] leading-7 text-slate-400 sm:text-base">Find contenders on the Trapezoid, save the games that test them, and keep track of what you’ve watched before Selection Sunday.</p>
            <StatGrid className="mt-7 grid-cols-2 sm:max-w-md">{[[curatedGames.length, "Film assignments"], [watched, "Games watched"]].map(([value, label]) => <Metric key={label} label={label} value={value} />)}</StatGrid>
        </header>
        <div className="mb-8 flex flex-wrap items-end justify-between gap-x-4 gap-y-2" style={{ boxShadow: "inset 0 -1px 0 var(--color-line)" }}>
            <Tabs label="March Lab sections" value={tab} onChange={switchTab} className="!shadow-none" items={tabs.map(([key, label]) => ({ key, label, count: key === "saved" ? activeCount : key === "watched" ? watched : 0 }))} />
        </div>
        {studyMessage && <div role="status" className="callout callout-accent mb-6 items-center"><Info aria-hidden="true" size={17} strokeWidth={2} /><p className="flex-1">{studyMessage}</p><button type="button" onClick={() => switchTab(studyMessage.startsWith("Game moved to Watched") ? "watched" : "saved")} className="btn btn-accent-ghost btn-sm gap-0.5 pr-2">{studyMessage.startsWith("Game moved to Watched") ? "Watched" : "Saved games"}<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></button></div>}
        {storageError && <div className="mb-6"><ErrorState>This browser could not save your saved and watched games. They may be lost when you leave.</ErrorState></div>}
        {discardError && <div className="mb-6"><ErrorState>This browser could not save your discarded games. They may return after reloading.</ErrorState></div>}
        <div key={tab} style={{ animation: "fade-rise 320ms var(--ease-arrive) both" }}>
        {tab === "trapezoid" && <TrapezoidPanel data={data} config={trapConfig} setConfig={setTrapConfig} entries={entries} onSave={save} onFilm={studyTeam} />}
        {tab === "film" && <section aria-labelledby="film-title">
            <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><h2 id="film-title" className="text-2xl font-semibold tracking-[-0.02em] text-slate-100">Film room</h2><label className="flex shrink-0 cursor-pointer items-center gap-3 text-[14px] text-slate-300"><input type="checkbox" role="switch" checked={showScores} onChange={(event) => setShowScores(event.target.checked)} className="switch" />Show final scores and stats</label></div>
            <div className="mb-3 flex flex-wrap items-center gap-2"><SearchField aria-label="Search film matchups" value={query} onChange={(value) => { setQuery(value); setTeamFilter(""); setLimit(8); }} placeholder="Search by team, matchup, or date" className="min-w-0 flex-1 sm:max-w-sm" />{teamFilter && <button type="button" onClick={() => setTeamFilter("")} aria-label={`Clear ${teamFilter} filter`} className="chip" data-active="true">{teamFilter} ×</button>}<button type="button" onClick={onRefresh} disabled={refreshing} className="btn btn-ghost btn-sm sm:ml-auto"><RefreshCw aria-hidden="true" size={14} strokeWidth={2} className={refreshing ? "animate-spin" : ""} />{refreshing ? "Loading new games…" : "Refresh games"}</button></div>
            {dataError && <p role="alert" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-negative"><CircleAlert aria-hidden="true" size={14} strokeWidth={2} />Games could not refresh. Try again when the data service is available.</p>}
            <p className="mb-2 text-sm leading-6 text-slate-300">Search covers completed {data.season} games through {formatDate(data.as_of)}. It skips saved, watched, and discarded games. Curated picks require both teams to rank in the KenPom top 150.</p>
            <p role="status" className="mb-6 text-sm leading-5 text-slate-300">{waitingForFilm ? "Searching completed games…" : filmError && searchingFilm ? "Search could not finish." : `${film.length} ${searchingFilm ? (film.length === 1 ? "available match" : "available matches") : (film.length === 1 ? "curated pick" : "curated picks")}${searchingFilm && excluded ? ` · ${excluded} already saved, watched, or discarded` : ""}`}{searchingFilm && !waitingForFilm ? <> · <button type="button" onClick={() => { setQuery(""); setTeamFilter(""); setLimit(8); }} className="link">Back to curated games</button></> : null}</p>
            <DataState loading={waitingForFilm} skeleton={<SkeletonCards count={2} className="grid gap-3" />} error={searchingFilm ? filmError : null} onRetry={refreshFilm} empty={!film.length ? searchingFilm ? (excluded ? "All matching games are saved, watched, or discarded." : "No completed games match. Try another team, matchup, or date.") : "You’ve gone through all available film with both teams in the KenPom top 150. As more qualifying games finish, refresh to refill your queue up to 36." : null}><div className="grid gap-3">{film.slice(0, limit).map((game) => <FilmStudyCard key={`${game.date}-${game.gameid}`} game={game} showScores={showScores} saved={Boolean(entries[gameEntry(game).id])} watched={entries[gameEntry(game).id]?.watched} onSave={save} onDiscard={discard} />)}</div>{film.length > limit && <div className="mt-6 flex justify-center"><button type="button" onClick={() => setLimit((value) => value + 8)} className="btn btn-secondary">Load more assignments <span className="font-normal text-slate-400">· {film.length - limit} remaining</span></button></div>}</DataState>
        </section>}
        {tab === "saved" && <SavedGames entries={refreshNotebook(entries, [...notebookGames, ...(filmData?.film_search_results || [])], data.game_watch || [])} update={update} remove={remove} onExplore={() => switchTab("film")} onWatched={() => switchTab("watched")} />}
        {tab === "watched" && <WatchedGames entries={entries} update={update} onSaved={() => switchTab("saved")} />}
        </div>
    </>;
}

export default function MarchLab() {
    const { data, loading, refreshing, error, refresh } = useApi("/march-lab");
    const upgraded = useRef("");
    useEffect(() => {
        const key = data ? `${data.season}:${data.as_of}` : "";
        if (data && data.queue_version !== 4 && !loading && !refreshing && upgraded.current !== key) {
            upgraded.current = key;
            refresh();
        }
    }, [data, loading, refreshing, refresh]);
    return <PageShell>{!data && <PageHeading title="March Lab" />}{data && error && <div role="status" className="callout callout-caution mb-6"><Info aria-hidden="true" size={17} strokeWidth={2} /><p>The latest data could not load. You can keep reviewing these picks; your choices are saved in this browser.</p></div>}
        {!data && error ? <EmptyState title="March Lab couldn’t load" action={<button type="button" onClick={refresh} className="btn btn-secondary">Try again</button>}>{error}</EmptyState> : <DataState loading={loading && !data} loadingMessage="Loading team profiles and Film room picks…" skeleton={<SkeletonCards count={6} />}>{data && <LabContent key={data.season} data={data} refreshing={Boolean(refreshing || loading)} dataError={error} onRefresh={refresh} />}</DataState>}
    </PageShell>;
}
