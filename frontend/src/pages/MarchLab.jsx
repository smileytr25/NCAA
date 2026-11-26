import { useEffect, useMemo, useRef, useState } from "react";
import { useApi } from "../hooks/useApi";
import { NOTEBOOK_CHANGED, activeNotebook, availableFilm, gameEntry, gameId, readDiscardedFilms, readNotebook, refreshNotebook, updateNotebookEntry } from "../lib/marchNotebook";
import { ChevronRight, CircleAlert, Info, RefreshCw } from "lucide-react";
import { DataState, Disclosure, EmptyState, ErrorState, Metric, PageShell, SearchField, SkeletonCards, StatGrid, Tabs } from "../components/ui";
import { FilmStudyCard } from "../components/march/StudyCards";
import SavedGames from "../components/march/SavedGames";
import WatchedGames from "../components/march/WatchedGames";
import TrapezoidPanel from "../components/march/TrapezoidPanel";
import { hydrateFilm, selectFilmQueue } from "../lib/marchQueue";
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
    };
    const update = (id, changes) => {
        commit((current) => updateNotebookEntry(current, id, changes));
        if (changes.watched === true) setStudyMessage("Game moved to Watched. Its full report is in the booklet once the game is final.");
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
        // Same-tab saves from the Pivot companion, which lives outside March Lab.
        const companionSave = (event) => {
            if (event.detail?.key !== storageKey) return;
            const next = readNotebook(storageKey);
            entriesRef.current = next;
            setEntries(next);
        };
        window.addEventListener("storage", sync);
        window.addEventListener(NOTEBOOK_CHANGED, companionSave);
        return () => { window.removeEventListener("storage", sync); window.removeEventListener(NOTEBOOK_CHANGED, companionSave); };
    }, [storageKey, discardKey]);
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

    return <>
        <header className="mb-8">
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
            <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 id="film-title" className="text-2xl font-semibold tracking-[-0.02em] text-slate-100">Film room</h2><p className="mt-2 max-w-2xl text-[15px] leading-6 text-slate-400">Interesting teams against meaningful opposition. Compare their playing styles, KenPom profiles, and the numbers that stood out.</p></div><label className="flex shrink-0 cursor-pointer items-center gap-3 text-[14px] text-slate-300"><input type="checkbox" role="switch" checked={showScores} onChange={(event) => setShowScores(event.target.checked)} className="switch" />Show final scores and stats</label></div>
            <div className="mb-3 flex flex-wrap items-center gap-2"><SearchField aria-label="Search film matchups" value={query} onChange={(value) => { setQuery(value); setLimit(8); }} placeholder="Search by team, matchup, or date" className="min-w-0 flex-1 sm:max-w-sm" />{teamFilter && <button type="button" onClick={() => setTeamFilter("")} aria-label={`Clear ${teamFilter} filter`} className="chip" data-active="true">{teamFilter} ×</button>}<button type="button" onClick={onRefresh} disabled={refreshing} className="btn btn-ghost btn-sm sm:ml-auto"><RefreshCw aria-hidden="true" size={14} strokeWidth={2} className={refreshing ? "animate-spin" : ""} />{refreshing ? "Loading new games…" : "Refresh games"}</button></div>
            <p className="mb-3 text-[13px] text-slate-500">Both teams must be KenPom top 150. Up to 36 qualifying games are available at a time.</p>
            {dataError && <p role="alert" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-negative"><CircleAlert aria-hidden="true" size={14} strokeWidth={2} />Games could not refresh. Try again when the data service is available.</p>}
            <p className="mb-6 text-[13px] leading-5 text-slate-500">{waitingForFilm ? "Searching this season…" : `${film.length} ${searchingFilm ? "games found across the season" : "available picks"}`}{searchingFilm && !waitingForFilm ? <> · <button type="button" onClick={() => { setQuery(""); setTeamFilter(""); setLimit(8); }} className="link">Back to curated games</button></> : null} · “Find replay” searches YouTube for the exact matchup and date; full-game availability isn’t verified.</p>
            <DataState loading={waitingForFilm} skeleton={<SkeletonCards count={2} className="grid gap-3" />} error={searchingFilm ? filmError : null} empty={!film.length ? searchingFilm ? "No available games match this search at the selected date. Try another team or matchup." : "You’ve gone through all available film with both teams in the KenPom top 150. As more qualifying games finish, refresh to refill your queue up to 36." : null}><div className="grid gap-3">{film.slice(0, limit).map((game, index) => <FilmStudyCard key={`${game.date}-${game.gameid}`} game={game} index={index} showScores={showScores} saved={Boolean(entries[gameEntry(game).id])} watched={entries[gameEntry(game).id]?.watched} onSave={save} onDiscard={discard} />)}</div>{film.length > limit && <div className="mt-6 flex justify-center"><button type="button" onClick={() => setLimit((value) => value + 8)} className="btn btn-secondary">Load more assignments <span className="font-normal text-slate-400">· {film.length - limit} remaining</span></button></div>}</DataState>
        </section>}
        {tab === "saved" && <SavedGames entries={refreshNotebook(entries, [...notebookGames, ...(filmData?.film_search_results || [])], data.game_watch || [])} update={update} remove={remove} onExplore={() => switchTab("film")} onWatched={() => switchTab("watched")} />}
        {tab === "watched" && <WatchedGames entries={entries} update={update} onSaved={() => switchTab("saved")} />}
        </div>
        <Disclosure summary="How the study list is built" className="mt-14 border-t border-line pt-6"><div className="grid gap-4 sm:grid-cols-2">
            <p>Film prioritizes two Top-100 teams (+20), a winner ranked at least 25 places below its opponent (+18), a close finish (up to +12), a tempo gap of at least five (+10), neutral floors (+5), opponent strength (up to +10), measured game-factor learning opportunities (up to +15), and earlier comparison samples (up to +4). The default list keeps up to 36 unsaved games. Only games with both teams in the KenPom top 150 qualify; no other games fill empty slots. Each team is initially limited to four appearances, then the limit relaxes to fill open places; saving or discarding a game finds the next eligible replacement. Discarded games stay hidden in this browser for the season. Search covers qualifying completed games through the selected date. Rankings are current at the selected cutoff, even for an earlier game. Finals and box scores come from this season through that date; ESPN fills gaps until canonical scores arrive.</p>
            <p>Notable numbers are selected from 19 shooting, passing, possession, rebounding, foul, steal, and block rates. Both high and low extremes matter. Short samples receive less weight; published percentiles require three team games and eight comparison teams. Raw box-score traits are not adjusted for opponent strength. Rating and poll dates may lag the selected date; early-season leads need more evidence.</p>
            <p>Playing-style labels describe observed pace, shot mix, and statistical tendencies. They do not identify a specific offensive or defensive scheme. The Trapezoid reference does not change game ordering. A regular-season result does not establish March eligibility, health, a seed, or replay availability. Your saved, watched and discarded teams and games stay in this browser for {data.season}; clearing browser storage removes them. Each finished game’s report is built automatically in the booklet; Ask Pivot answers questions about a game and doesn’t change it.</p>
        </div></Disclosure>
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
    return <PageShell>{data && error && <div role="status" className="callout callout-caution mb-6"><Info aria-hidden="true" size={17} strokeWidth={2} /><p>The latest data could not load. You can keep reviewing these picks; your choices are saved in this browser.</p></div>}
        {!data && error ? <EmptyState title="March Lab couldn’t load" action={<button type="button" onClick={refresh} className="btn btn-secondary">Try again</button>}>{error}</EmptyState> : <DataState loading={loading && !data} skeleton={<SkeletonCards count={6} />}>{data && <LabContent key={data.season} data={data} refreshing={Boolean(refreshing || loading)} dataError={error} onRefresh={refresh} />}</DataState>}
    </PageShell>;
}
