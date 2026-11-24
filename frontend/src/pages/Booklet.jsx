import { useEffect, useMemo, useState } from "react";
import { ChevronRight, Printer } from "lucide-react";
import { DataState, EmptyState, PageShell, SearchField, SkeletonCards } from "../components/ui";
import AnalyticsView from "../components/companion/AnalyticsView";
import AiAssessmentCard from "../components/companion/AiAssessmentCard";
import { useApi } from "../hooks/useApi";
import { useTimepoint } from "../hooks/useTimepoint";
import { getData } from "../services/apiClient";
import { formatDate } from "../lib/api";
import { assessmentRecord } from "../lib/marchNotebook";

const VENUE = { home: "vs", away: "at", neutral: "vs" };
const one = (value) => (value == null ? "—" : Number(value).toFixed(1));

/** One saved game: Pivot's notes (when a report exists), then the full Analytics report. */
function GamePage({ game, team, page, open, onToggle }) {
    const title = `${formatDate(game.date)} · ${VENUE[game.venue]} ${game.opponent}${game.venue === "neutral" ? " (neutral)" : ""}`;
    const report = page?.report?.assessment ? { ...assessmentRecord(page.report), analytics: undefined } : null;
    return <article className="booklet-page rounded-xl bg-surface ring-1 ring-line" data-gameid={game.gameid}>
        <button type="button" onClick={onToggle} aria-expanded={open} className="no-print-toggle flex w-full items-center gap-3 rounded-xl px-4 py-3 text-left hover:bg-raised/50">
            <ChevronRight aria-hidden="true" size={16} className={`shrink-0 text-slate-500 transition-transform ${open ? "rotate-90 text-accent" : ""}`} />
            <span className="min-w-0 flex-1 text-[14.5px] font-semibold text-slate-100">{title}</span>
            {game.result && <span className={`text-[13px] font-semibold tabular-nums ${game.result === "W" ? "text-positive" : "text-negative"}`}>{game.result} {game.score}</span>}
        </button>
        <h2 className="print-only px-4 pt-2 text-[18px] font-semibold">{team} {title} {game.result ? `· ${game.result} ${game.score}` : ""}</h2>
        {open && <div className="px-4 pb-5">
            {!page ? <p className="py-6 text-[13px] text-slate-500">Loading this page…</p> : <>
                {report && <div className="mt-1"><AiAssessmentCard record={report} team={null} /></div>}
                <AnalyticsView store={page.store} />
            </>}
        </div>}
    </article>;
}

function Summary({ season, team }) {
    const { data } = useApi("/booklet/team", { season, team });
    if (!data?.games) return null;
    const f = data.factors || {};
    const kp = data.kenpom;
    const opp = data.opponent_rank;
    const oppText = opp ? `avg opponent #${Math.round(opp.average)} at game time (${opp.games} ${opp.games === 1 ? "game" : "games"})` : null;
    const ranks = [
        kp && ["KenPom", `#${kp.rank}`, `as of ${formatDate(kp.date)}`],
        kp && ["Offense", `#${kp.off_rank}`, "adjusted"],
        kp && ["Defense", `#${kp.def_rank}`, "adjusted"],
        kp?.sos_rank ? ["Strength of schedule", `#${kp.sos_rank}`, oppText || "KenPom"]
            : opp && ["Avg opponent KenPom", `#${Math.round(opp.average)}`, `at game time · ${opp.games} ${opp.games === 1 ? "game" : "games"}`],
    ].filter(Boolean);
    return <div className="grid gap-4 lg:grid-cols-2">
        {ranks.length > 0 && <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:col-span-2">
            {ranks.map(([label, value, sub]) => <div key={label} className="rounded-lg bg-canvas/60 px-3 py-2.5 ring-1 ring-line">
                <dt className="text-[11.5px] text-slate-500">{label}</dt>
                <dd className="mt-0.5 text-[20px] font-semibold tabular-nums text-slate-100">{value}</dd>
                <dd className="text-[11.5px] leading-4 text-slate-400">{sub}</dd>
            </div>)}
        </dl>}
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5 lg:col-span-2">
            {[["Points per possession", data.ppp?.toFixed(2)], ["eFG%", one(f.efg)], ["TO%", one(f.tov)], ["OREB%", one(f.orb)], ["FT rate", one(f.ftr)]].map(([label, value]) =>
                <div key={label} className="rounded-lg bg-canvas/60 px-3 py-2.5 ring-1 ring-line"><dt className="text-[11.5px] text-slate-500">{label}</dt><dd className="mt-0.5 text-[16px] font-semibold tabular-nums text-slate-100">{value ?? "—"}</dd></div>)}
        </dl>
        <div><p className="mb-1.5 text-[12.5px] font-medium text-slate-300">Leaders by average Game Score</p>
            <table className="data-table data-table-compact w-full text-[12px] [&_td]:h-8 [&_td]:px-2 [&_th]:px-2"><thead><tr><th>Player</th><th className="num">GP</th><th className="num">MIN</th><th className="num">PTS</th><th className="num">GmSc</th></tr></thead>
                <tbody>{data.leaders.map((p) => <tr key={p.player}><td className="text-slate-200">{p.player}</td><td className="num">{p.games}</td><td className="num">{one(p.minutes)}</td><td className="num">{one(p.points)}</td><td className="num">{one(p.game_score)}</td></tr>)}</tbody></table></div>
        <div><p className="mb-1.5 text-[12.5px] font-medium text-slate-300">On-court impact, 40+ minutes</p>
            {data.impact.length ? <table className="data-table data-table-compact w-full text-[12px] [&_td]:h-8 [&_td]:px-2 [&_th]:px-2"><thead><tr><th>Player</th><th className="num">MIN</th><th className="num">+/-</th><th className="num">Per 40</th></tr></thead>
                <tbody>{data.impact.map((p) => <tr key={p.player}><td className="text-slate-200">{p.player}</td><td className="num">{one(p.minutes)}</td><td className="num">{p.plus_minus > 0 ? "+" : ""}{p.plus_minus}</td><td className="num">{p.per_40 > 0 ? "+" : ""}{one(p.per_40)}</td></tr>)}</tbody></table>
                : <p className="text-[12.5px] text-slate-500">Needs at least 40 minutes of lineup data.</p>}</div>
    </div>;
}

function Chapter({ season, chapter, onJump }) {
    const owned = chapter.games.filter((game) => game.here);
    const [open, setOpen] = useState(() => new Set());
    const [pages, setPages] = useState({});
    const [printing, setPrinting] = useState(false);
    const load = (gameid) => pages[gameid] ? Promise.resolve(pages[gameid])
        : getData(`/booklet/page/${encodeURIComponent(gameid)}`).then((page) => { setPages((all) => ({ ...all, [gameid]: page })); return page; });
    const toggle = (gameid) => {
        setOpen((keys) => { const next = new Set(keys); if (next.has(gameid)) next.delete(gameid); else next.add(gameid); return next; });
        load(gameid).catch(() => {});
    };
    const printChapter = async () => {
        setPrinting(true);
        for (const game of owned) await load(game.gameid).catch(() => null);  // Sequential: gentle on the API.
        setOpen(new Set(owned.map((game) => game.gameid)));
        setTimeout(() => { window.print(); setPrinting(false); }, 400);
    };
    return <section aria-label={`${chapter.team} chapter`} className="space-y-4">
        <div className="booklet-chapter-head flex flex-wrap items-end justify-between gap-3">
            <div><h2 className="text-2xl font-semibold tracking-[-0.02em] text-slate-100">{chapter.team}</h2>
                <p className="mt-1 text-[13.5px] text-slate-400">{chapter.wins}-{chapter.losses} in saved games · {owned.length} {owned.length === 1 ? "page" : "pages"} in this chapter · {season}</p></div>
            <button type="button" onClick={printChapter} disabled={printing || !owned.length} className="no-print btn btn-secondary btn-sm"><Printer aria-hidden="true" size={15} />{printing ? "Preparing pages…" : "Print chapter / Save PDF"}</button>
        </div>
        <Summary season={season} team={chapter.team} />
        <div className="space-y-2">
            {chapter.games.map((game) => game.here
                ? <GamePage key={game.gameid} game={game} team={chapter.team} page={pages[game.gameid]} open={open.has(game.gameid)} onToggle={() => toggle(game.gameid)} />
                : <p key={game.gameid} className="no-print rounded-xl px-4 py-2.5 text-[13.5px] text-slate-400 ring-1 ring-line">
                    {formatDate(game.date)} · {VENUE[game.venue]} {game.opponent}{game.result ? ` · ${game.result} ${game.score}` : ""} · <button type="button" onClick={() => onJump(game.owner)} className="link">in {game.owner}’s chapter</button>
                </p>)}
        </div>
    </section>;
}

export default function Booklet() {
    const { season } = useTimepoint();
    const { data, loading, error } = useApi(season ? "/booklet" : null, { season });
    const [query, setQuery] = useState("");
    const [team, setTeam] = useState("");
    const chapters = useMemo(() => data?.chapters || [], [data]);
    const shown = chapters.filter((chapter) => chapter.team.toLowerCase().includes(query.trim().toLowerCase()));
    const current = chapters.find((chapter) => chapter.team === team) || null;
    useEffect(() => { window.scrollTo({ top: 0 }); }, [team]);
    return <PageShell>
        <div className="no-print mb-6"><h1 className="text-3xl font-semibold tracking-[-0.03em] text-slate-100">Analytics booklet</h1>
            <p className="mt-2 max-w-2xl text-[15px] leading-6 text-slate-400">Every saved game Analytics page for {season}, one chapter per team in date order. Each game lives in its home team’s chapter; the other team’s chapter links to it.</p></div>
        <DataState loading={loading} error={error} skeleton={<SkeletonCards count={4} />}
            empty={!chapters.length ? `No Analytics pages are saved for ${season} yet. Pages are saved with every Pivot report, or build them for every game with: python -m utility.analytics.archive build --season ${season}` : null}>
            <div className="booklet-grid grid gap-8 lg:grid-cols-[240px_minmax(0,1fr)]">
                <nav aria-label="Chapters" className="no-print space-y-3 lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto">
                    <SearchField aria-label="Search teams" value={query} onChange={setQuery} placeholder="Search teams" size="sm" />
                    <p className="text-[12px] text-slate-500">{data?.pages || 0} pages · {chapters.length} teams</p>
                    <ul className="space-y-0.5">{shown.map((chapter) => {
                        return <li key={chapter.team}><button type="button" onClick={() => setTeam(chapter.team)} aria-current={team === chapter.team ? "true" : undefined}
                            className={`flex w-full items-center rounded-lg px-2.5 py-1.5 text-left text-[13.5px] ${team === chapter.team ? "bg-raised text-slate-100" : "text-slate-300 hover:bg-raised/60"}`}>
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
