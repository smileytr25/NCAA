import { Fragment } from "react";
import GameSheet from "./GameSheet";
import GameSheetCharts from "./GameSheetCharts";
import TeamProfile from "./TeamProfile";
import { MatchupColors, TeamColor, TeamColorsContext } from "../../context/TeamColorsContext";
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
        <div className="mt-8 max-w-[5.6in] space-y-2 text-[12.5px] leading-5 text-slate-300">
            <p><span className="font-semibold text-slate-100">How to read it.</span> Each chapter opens with the team’s season profile: its identity, where it ranks against Division I, the March checklist, what its best games have in common, its résumé and who carries it.</p>
            <p>Each game follows on two pages, told from the chapter team’s side. The headline and the numbered keys are the storylines worth the most points; the margin ledger splits the final margin exactly into shot-making, the turnover battle, the offensive glass and the rest. Tables are ordered by what mattered most in that game, and ▸ marks the rows behind the headline.</p>
        </div>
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
                    <span className="text-slate-500">{entry.record}{entry.rank ? ` · #${entry.rank}` : ""}</span>
                    <span className="min-w-4 flex-1 border-b border-dotted border-line-strong" />
                    <span className="tabular-nums text-slate-300">{entry.page}</span>
                </li>)}
            </ol>)}
        </div>
    </section>)}</>;
}

/** One team's chapter: its one-page season profile, then two pages for every game it played (the sheet, then players and lineups). */
export function BookChapter({ chapter, summary, pages, season, colors = {} }) {
    return <TeamColorsContext.Provider value={colors}><article className="book-chapter">
        <TeamColor team={chapter.team}><TeamProfile chapter={chapter} data={summary} season={season} /></TeamColor>
        {chapter.games.map((game) => {
            const page = pages[game.gameid];
            // Every game takes exactly two pages (the sheet, then players and lineups), so page numbers stay predictable.
            if (!page) return <Fragment key={game.gameid}>{[0, 1].map((at) => <section key={at} className="book-sheet booklet-page">
                <h3 className="text-[15px] font-semibold text-slate-100">{chapter.team} · {gameTitle(game)}</h3>
                <p className="mt-2 text-[12px] text-slate-500">This game’s Analytics page is not saved yet.</p>
            </section>)}</Fragment>;
            const { away, home } = page.store?.teams || {};
            return <MatchupColors key={game.gameid} a={chapter.team} b={chapter.team === away ? home : away}>
                <GameSheet store={page.store} report={page.report?.assessment} us={chapter.team} watch={page.watch} winProbability={page.win_probability}
                    title={gameTitle(game)} result={game.result ? `${game.result} ${game.score}` : null} />
                <GameSheetCharts store={page.store} us={chapter.team} title={gameTitle(game)} />
            </MatchupColors>;
        })}
    </article></TeamColorsContext.Provider>;
}
