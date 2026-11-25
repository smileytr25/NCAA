import ChapterSummary from "./ChapterSummary";
import { Fragment } from "react";
import GameSheet from "./GameSheet";
import GameSheetCharts from "./GameSheetCharts";
import { formatDate } from "../../lib/api";

/*
 * The exported Analytics book: pure components (data in, markup out) that the
 * export script renders to PDF. Unlike the on-screen booklet, every game
 * appears in both teams' chapters, so each chapter reads on its own.
 */

const VENUE = { home: "vs", away: "at", neutral: "vs" };

function gameTitle(game) {
    return `${formatDate(game.date)} · ${VENUE[game.venue]} ${game.opponent}${game.venue === "neutral" ? " (neutral)" : ""}`;
}

export function BookCover({ season, letter, chapters, pages, builtAt }) {
    return <section className="book-cover flex min-h-[9in] flex-col justify-center px-10">
        <p className="text-[14px] font-semibold uppercase tracking-[0.12em] text-slate-500">Courtside</p>
        <h1 className="mt-3 text-[44px] font-semibold leading-tight tracking-[-0.02em] text-slate-100">Analytics booklet</h1>
        <p className="mt-2 text-[24px] text-slate-300">{season} season{letter ? ` · Teams ${letter}` : ""}</p>
        <p className="mt-10 text-[14px] leading-6 text-slate-400">{chapters} team chapters · {pages} games, two pages each · every game in both teams’ chapters</p>
        <p className="text-[13px] text-slate-500">Built {builtAt}</p>
    </section>;
}

/**
 * Table of contents. ``pages`` is the entries already split into printed
 * pages, two columns each, so every entry's position on its page can be
 * measured and turned into a clickable link in the finished PDF.
 */
export function BookToc({ pages }) {
    return <>{pages.map((columns, pageIndex) => <section key={pageIndex} className="book-toc-page" data-toc-page={pageIndex}>
        {pageIndex === 0 && <h2 className="mb-4 text-[26px] font-semibold text-slate-100">Contents</h2>}
        <div className="grid grid-cols-2 gap-x-10">
            {columns.map((column, columnIndex) => <ol key={columnIndex} className="text-[12.5px] leading-6">
                {column.map((entry) => <li key={entry.team} data-toc-entry={entry.index} className="flex items-baseline gap-2">
                    <span className="text-slate-100">{entry.team}</span>
                    <span className="text-slate-500">{entry.record}</span>
                    <span className="min-w-4 flex-1 border-b border-dotted border-line-strong" />
                    <span className="tabular-nums text-slate-300">{entry.page}</span>
                </li>)}
            </ol>)}
        </div>
    </section>)}</>;
}

/** One team's chapter: its season summary, then two pages for every game it played (the sheet, then players and lineups). */
export function BookChapter({ chapter, summary, pages }) {
    return <article className="book-chapter">
        <div className="book-chapter-title mb-5">
            <p className="text-[12px] font-semibold uppercase tracking-[0.12em] text-slate-500">Chapter</p>
            <h2 className="text-[32px] font-semibold tracking-[-0.02em] text-slate-100">{chapter.team}</h2>
            <p className="mt-1 text-[14px] text-slate-400">{chapter.wins}-{chapter.losses} in these games · {chapter.games.length} {chapter.games.length === 1 ? "game" : "games"}</p>
        </div>
        <ChapterSummary data={summary} />
        {chapter.games.map((game) => {
            const page = pages[game.gameid];
            // Every game takes exactly two pages (the sheet, then players and lineups), so page numbers stay predictable.
            if (!page) return <Fragment key={game.gameid}>{[0, 1].map((at) => <section key={at} className="book-sheet booklet-page">
                <h3 className="text-[15px] font-semibold text-slate-100">{chapter.team} · {gameTitle(game)}</h3>
                <p className="mt-2 text-[12px] text-slate-500">This game’s Analytics page is not saved yet.</p>
            </section>)}</Fragment>;
            return <Fragment key={game.gameid}>
                <GameSheet store={page.store} report={page.report?.assessment} us={chapter.team} watch={page.watch}
                    title={gameTitle(game)} result={game.result ? `${game.result} ${game.score}` : null} />
                <GameSheetCharts store={page.store} us={chapter.team} title={gameTitle(game)} />
            </Fragment>;
        })}
    </article>;
}
