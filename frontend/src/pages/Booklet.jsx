import { formatUpdateTime } from "../lib/freshness";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { BookOpen, ChevronRight, Download, FolderOpen, LoaderCircle, Printer } from "lucide-react";
import { DataState, EmptyState, PageShell, SearchField, SkeletonCards } from "../components/ui";
import { Select } from "../components/ui/Field";
import AnalyticsView from "../components/companion/AnalyticsView";
import TeamProfile from "../components/booklet/TeamProfile";
import { MatchupColors, TeamColor } from "../context/TeamColorsContext";
import { GameStoryPanel } from "../components/booklet/GameSheet";
import WinProbabilityChart from "../components/WinProbabilityChart";
import { watchLine } from "../lib/watchLine";
import { useApi } from "../hooks/useApi";
import { useTimepoint } from "../hooks/useTimepoint";
import { apiLink, getData, sendData } from "../services/apiClient";
import { formatDate } from "../lib/api";

const VENUE = { home: "vs", away: "at", neutral: "vs" };

/** One game's report, built automatically from its data once the game is final: the story, then the full Analytics report. */

/** The other team in a saved Analytics page. */
function opponentOf(store, team) {
    const { away, home } = store?.teams || {};
    return team === away ? home : away;
}

function GamePage({ game, team, page, error, open, onToggle, onRetry }) {
    const title = `${formatDate(game.date)} · ${VENUE[game.venue]} ${game.opponent}${game.venue === "neutral" ? " (neutral)" : ""}`;
    return <article className="booklet-page rounded-xl bg-surface ring-1 ring-line" data-gameid={game.gameid}>
        <button type="button" onClick={onToggle} aria-expanded={open} className="no-print-toggle flex w-full items-center gap-3 rounded-xl px-4 py-3 text-left hover:bg-raised/50">
            <ChevronRight aria-hidden="true" size={16} className={`shrink-0 text-slate-500 transition-transform ${open ? "rotate-90 text-accent" : ""}`} />
            <span className="min-w-0 flex-1 text-[14.5px] font-semibold text-slate-100">{title}</span>
            {game.result && <span className={`text-[13px] font-semibold tabular-nums ${game.result === "W" ? "text-positive" : "text-negative"}`}>{game.result} {game.score}</span>}
        </button>
        <h2 className="print-only px-4 pt-2 text-[18px] font-semibold">{team} {title} {game.result ? `· ${game.result} ${game.score}` : ""}</h2>
        {open && <div className="px-4 pb-5">
            <DataState loading={!page && !error} error={error} onRetry={onRetry} loadingMessage="Loading this report…" skeleton={<SkeletonCards count={1} />}>
            {page && <>
                {watchLine(page.watch) && <p className="mb-3 text-[13px] text-slate-400">{watchLine(page.watch)}</p>}
                {/* Chapter-team panels draw "us" in --viz-away; the analytics view draws away/home. Same colors per team either way. */}
                <MatchupColors a={team} b={opponentOf(page.store, team)}>
                    <div className="mb-3"><GameStoryPanel store={page.store} us={team} /></div>
                    {page.win_probability && <div className="mb-4"><WinProbabilityChart series={page.win_probability} us={team} /></div>}
                </MatchupColors>
                <MatchupColors a={page.store?.teams?.away} b={page.store?.teams?.home}><AnalyticsView store={page.store} /></MatchupColors>
            </>}
            </DataState>
        </div>}
    </article>;
}

function Summary({ season, chapter, data, loading, error, refresh }) {
    return <DataState loading={loading} loadingMessage="Loading team report summary…" error={error} onRetry={refresh} skeleton={<SkeletonCards count={1} />}>{data && <div className="overflow-x-auto rounded-xl bg-surface p-5 ring-1 ring-line">
        <div className="min-w-[720px]"><TeamColor team={chapter.team}><TeamProfile chapter={chapter} data={data} season={season} className="booklet-page" /></TeamColor></div>
    </div>}</DataState>;
}

function Chapter({ season, chapter, onJump }) {
const { data: summaryData, loading: summaryLoading, error: summaryError, refresh: refreshSummary } = useApi("/booklet/team", { season, team: chapter.team });
    const owned = chapter.games.filter((game) => game.here);
    const [open, setOpen] = useState(() => new Set());
    const [pages, setPages] = useState({});
    const [pageErrors, setPageErrors] = useState({});
    const [printing, setPrinting] = useState(false);
    const load = async (gameid) => {
        if (pages[gameid]) return pages[gameid];
        setPageErrors((all) => ({ ...all, [gameid]: null }));
        try {
            const page = await getData(`/booklet/page/${encodeURIComponent(gameid)}`);
            setPages((all) => ({ ...all, [gameid]: page }));
            return page;
        } catch (failure) {
            setPageErrors((all) => ({ ...all, [gameid]: failure.message }));
            return null;
        }
    };
    const toggle = (gameid) => {
        setOpen((keys) => { const next = new Set(keys); if (next.has(gameid)) next.delete(gameid); else next.add(gameid); return next; });
        if (!open.has(gameid)) load(gameid);
    };
    const printChapter = async () => {
        setPrinting(true);
        for (const game of owned) await load(game.gameid);  // Sequential: gentle on the API.
        setOpen(new Set(owned.map((game) => game.gameid)));
        setTimeout(() => { window.print(); setPrinting(false); }, 400);
    };
    return <section aria-label={`${chapter.team} chapter`} className="space-y-4">
        <div className="booklet-chapter-head flex flex-wrap items-end justify-between gap-3">
            <div><h2 className="text-2xl font-semibold tracking-[-0.02em] text-slate-100">{chapter.team}</h2>
                <p className="mt-1 text-[13.5px] text-slate-400">{chapter.wins}-{chapter.losses} in saved games · {owned.length} {owned.length === 1 ? "report" : "reports"} in this chapter · {season}</p></div>
            <button type="button" onClick={printChapter} disabled={printing || !owned.length || summaryLoading || !!summaryError || !summaryData} className="no-print btn btn-secondary btn-sm"><Printer aria-hidden="true" size={15} />{printing ? "Preparing pages…" : summaryError ? "Summary unavailable" : summaryLoading || !summaryData ? "Loading summary…" : "Print chapter / Save PDF"}</button>
        </div>
        <Summary season={season} chapter={chapter} data={summaryData} loading={summaryLoading} error={summaryError} refresh={refreshSummary} />
        <div className="space-y-2">
            {chapter.games.map((game) => game.here
                ? <GamePage key={game.gameid} game={game} team={chapter.team} page={pages[game.gameid]} error={pageErrors[game.gameid]} onRetry={() => load(game.gameid)} open={open.has(game.gameid)} onToggle={() => toggle(game.gameid)} />
                : <p key={game.gameid} className="no-print rounded-xl px-4 py-2.5 text-[13.5px] text-slate-400 ring-1 ring-line">
                    {formatDate(game.date)} · {VENUE[game.venue]} {game.opponent}{game.result ? ` · ${game.result} ${game.score}` : ""} · <button type="button" onClick={() => onJump(game.owner)} className="link">in {game.owner}’s chapter</button>
                </p>)}
        </div>
    </section>;
}

const RUNNING = new Set(["starting", "rendering", "assembling"]);

/**
 * Builds PDF books on the API host: a letter book with every team whose name
 * starts with that letter, or the full season as a folder in Downloads holding
 * every letter book. Each book has a cover, clickable contents and two pages
 * per game, with every game in both teams' chapters.
 */
function ExportBook({ season, chapters }) {
    const [letter, setLetter] = useState("");
    const [status, setStatus] = useState(null);
    const [error, setError] = useState("");
    const running = RUNNING.has(status?.state);
    const letters = useMemo(() => {
        const counts = {};
        chapters.forEach((chapter) => { const first = chapter.team.trim()[0]?.toUpperCase(); if (/[A-Z]/.test(first || "")) counts[first] = (counts[first] || 0) + 1; });
        return Object.entries(counts).sort(([x], [y]) => x.localeCompare(y));
    }, [chapters]);
    useEffect(() => {
        let cancelled = false, timer;
        const poll = () => getData("/booklet/export", { season, letter }).then((next) => {
            if (cancelled) return;
            setStatus(next);
            if (RUNNING.has(next.state)) timer = setTimeout(poll, 3000);
        }).catch(() => {});
        poll();
        return () => { cancelled = true; clearTimeout(timer); };
    }, [season, letter, running]);
    const start = async () => {
        setError("");
        try { setStatus(await sendData("/booklet/export", { body: { season, letter: letter || null } })); } catch (failure) { setError(failure.message); }
    };
    const reveal = async () => {
        setError("");
        try { await sendData("/booklet/export/reveal", { body: { season } }); } catch (failure) { setError(failure.message); }
    };
    const label = letter ? `the ${letter} book` : "the full book";
    const current = !letter && status?.letter_book ? ` · ${status.letter_book} book (${status.book} of ${status.books})` : "";
    const progress = status?.total ? `chapter ${Math.min(status.done + 1, status.total)} of ${status.total}${current}${status.team ? ` · ${status.team}` : ""}` : "starting";
    const ready = letter ? status?.file_ready : status?.folder_ready;
    const folderName = status?.folder?.split("/").slice(-2).join("/");
    return <div className="flex flex-wrap items-center gap-3">
        <Select size="sm" aria-label="Which book to export" value={letter} onChange={(event) => setLetter(event.target.value)} disabled={running}>
            <option value="">Full book · {chapters.length} teams</option>
            {letters.map(([first, count]) => <option key={first} value={first}>Teams {first} · {count} {count === 1 ? "team" : "teams"}</option>)}
        </Select>
        {running
            ? <span className="inline-flex items-center gap-2 text-[13px] text-slate-300"><LoaderCircle aria-hidden="true" size={15} className="animate-spin text-accent" />
                {status.state === "assembling" ? `Assembling ${letter ? label : `the ${status.letter_book || ""} book${current}`}…` : `Building ${label}: ${progress}`}</span>
            : <button type="button" onClick={start} className="btn btn-secondary btn-sm"><BookOpen aria-hidden="true" size={15} />{ready ? "Rebuild" : letter ? "Export PDF" : "Export to Downloads"}</button>}
        {status?.file_ready && !running && <a href={apiLink("/booklet/export/file", { season, ...(letter ? { letter } : {}) })} className="btn btn-primary btn-sm">
            <Download aria-hidden="true" size={15} />Download {label}{status.pages ? ` · ${status.pages} pages` : ""}</a>}
        {!letter && ready && !running && <button type="button" onClick={reveal} className="btn btn-primary btn-sm" title={status.folder}>
            <FolderOpen aria-hidden="true" size={15} />Open {folderName}{status.books ? ` · ${status.books} books` : ""}</button>}
        {(error || status?.state === "failed") && <span role="alert" className="text-[13px] text-negative">{error || status.error}</span>}
    </div>;
}

export default function Booklet() {
    const { season } = useTimepoint();
    const { data, loading, error, refresh } = useApi(season ? "/booklet" : null, { season }, { refreshInterval: 65000 });
    const updater = data?.auto_build;
    const lastRun = updater?.last_run;
    const lastChecked = formatUpdateTime(lastRun?.finished_at);
    const [query, setQuery] = useState("");
    const [params] = useSearchParams();
    const [team, setTeam] = useState(() => params.get("team") || "");
    const chapters = useMemo(() => data?.chapters || [], [data]);
    const shown = chapters.filter((chapter) => chapter.team.toLowerCase().includes(query.trim().toLowerCase()));
    const current = chapters.find((chapter) => chapter.team === team) || null;
    useEffect(() => { window.scrollTo({ top: 0 }); }, [team]);
    return <PageShell>
        <div className="page-banner no-print mb-6"><h1 className="text-3xl font-semibold tracking-[-0.03em] text-slate-100">Analytics booklet</h1>
            <p className="mt-2 max-w-2xl text-[15px] leading-6 text-slate-400">Every finished game’s Analytics report for {season}, built automatically as completed results arrive, one chapter per team in date order. Each game lives in its home team’s chapter; the other team’s chapter links to it. The exported book repeats every game in both teams’ chapters.</p>
            {updater && <p role="status" className={`mt-2 text-sm ${updater.state === "stale" || lastRun?.ok === false ? "text-caution" : "text-slate-300"}`}>
                {({
                    disabled: "Automatic report updates are off.",
                    archived: "Automatic builds currently cover the active season.",
                    waiting: "Waiting for the first automatic report check.",
                    running: "Report build in progress.",
                    stale: "Report updater is overdue.",
                    current: `Automatic checks run every ${updater.every_minutes} minutes while the API is running.`,
                })[updater.state]}
                {lastChecked && ` Last check ${lastChecked} · ${lastRun.ok ? `${lastRun.built} new${lastRun.failed ? `, ${lastRun.failed} failed` : ""}` : "check failed"}.`}
            </p>}
            {data && <div className="mt-4"><ExportBook season={season} chapters={chapters} /></div>}</div>
        <DataState loading={loading} loadingMessage="Loading report chapters…" error={error} onRetry={refresh} skeleton={<SkeletonCards count={4} />}
            empty={!chapters.length ? `No game reports for ${season} yet. They are built automatically while the Courtside API runs, on the scheduled updater cadence, or all at once with: python -m utility.analytics.archive build --season ${season}` : null}>
            <div className="booklet-grid grid gap-8 lg:grid-cols-[240px_minmax(0,1fr)]">
                <nav aria-label="Chapters" className="no-print space-y-3 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto">
                    <SearchField aria-label="Search teams" value={query} onChange={setQuery} placeholder="Search teams" size="sm" />
                    <p className="text-[12px] text-slate-500">{data?.pages || 0} {data?.pages === 1 ? "report" : "reports"} · {chapters.length} teams</p>
                    <ul className="space-y-0.5">{shown.map((chapter) => {
                        return <li key={chapter.team}><button type="button" onClick={() => setTeam(chapter.team)} aria-current={team === chapter.team ? "true" : undefined}
                            className={`flex min-h-9 w-full items-center rounded-lg px-2.5 py-1.5 text-left text-sm ${team === chapter.team ? "bg-raised text-slate-100" : "text-slate-300 hover:bg-raised/60"}`}>
                            <span className="truncate">{chapter.team}</span></button></li>;
                    })}</ul>
                </nav>
                <div className="min-w-0">
                    {current ? <Chapter key={current.team} season={season} chapter={current} onJump={setTeam} />
                        : <EmptyState title="Pick a chapter">Choose a team to read its season of Analytics pages, or print a chapter as a PDF.</EmptyState>}
                </div>
            </div>
        </DataState>
    </PageShell>;
}
