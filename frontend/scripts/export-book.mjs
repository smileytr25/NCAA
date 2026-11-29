#!/usr/bin/env node
/**
 * Export the season's Analytics booklet as one PDF book.
 *
 *   node scripts/export-book.mjs --season 2026-27 [--api http://127.0.0.1:4000/api]
 *        [--letter S | --split-dir DIR] [--teams "Duke,Florida"] [--out ../.local/booklets/analytics-booklet-2026-27.pdf] [--progress file.json]
 *
 * --letter builds a letter book: only the teams whose names start with that letter.
 * --split-dir builds every letter book, one PDF each, into that folder
 *   (e.g. ~/Downloads/Courtside Analytics booklet 2026-27).
 *
 * Book layout: cover, table of contents with page numbers, then one chapter
 * per D-I team (alphabetical). Each chapter opens with the team's one-page
 * season profile (its March read), followed by two pages for every game the
 * team played, in date order: the story sheet, then players and lineups. Unlike the on-screen booklet, a game
 * appears in both teams' chapters. Every page after the cover is numbered.
 *
 * Needs the API running (it serves the saved pages) and a local Chromium
 * (Playwright's cached browser). Chapters render one at a time to temporary
 * PDFs, then merge, so memory stays flat however long the season gets.
 */
import { createServer } from "vite";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { chromium } from "playwright-core";
import { PDFDocument, PDFHexString, PDFName, PDFNull, StandardFonts, rgb } from "pdf-lib";
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function args() {
    const out = {};
    const argv = process.argv.slice(2);
    for (let i = 0; i < argv.length; i += 1) {
        if (argv[i].startsWith("--")) out[argv[i].slice(2)] = argv[i + 1]?.startsWith("--") || argv[i + 1] === undefined ? true : argv[++i];
    }
    if (!out.season) throw new Error("--season is required, e.g. --season 2026-27");
    out.api = (out.api || "http://127.0.0.1:4000/api").replace(/\/$/, "");
    out.letter = typeof out.letter === "string" && /^[A-Za-z]$/.test(out.letter) ? out.letter.toUpperCase() : null;
    const suffix = out.letter ? `-${out.letter}` : "";
    out.out = path.resolve(out.out || path.join(ROOT, "..", ".local", "booklets", `analytics-booklet-${out.season}${suffix}.pdf`));
    out.splitDir = typeof out["split-dir"] === "string" ? path.resolve(out["split-dir"].replace(/^~(?=$|\/)/, homedir())) : null;
    out.teams = typeof out.teams === "string" ? new Set(out.teams.split(",").map((team) => team.trim()).filter(Boolean)) : null;
    return out;
}

const options = args();

/** File name of a letter book (or the full book) inside the split folder, matching the API's download name. */
const bookName = (letter) => `Courtside Analytics booklet ${options.season}${letter ? ` - Teams ${letter}` : ""}.pdf`;

function progress(state) {
    if (!options.progress) return;
    const file = path.resolve(options.progress);
    mkdirSync(path.dirname(file), { recursive: true });
    writeFileSync(`${file}.tmp`, JSON.stringify({ ...state, season: options.season, updated_at: new Date().toISOString(), pid: process.pid }));
    renameSync(`${file}.tmp`, file);
}

async function getJson(route, params = {}) {
    const url = new URL(`${options.api}${route}`);
    Object.entries(params).forEach(([key, value]) => url.searchParams.set(key, value));
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${url.pathname} returned HTTP ${response.status}`);
    return response.json();
}

/** Playwright's own lookup first, then the browsers already in its cache. */
async function launch() {
    try {
        return await chromium.launch();
    } catch {
        const cache = process.env.PLAYWRIGHT_BROWSERS_PATH || path.join(homedir(), "Library", "Caches", "ms-playwright");
        const names = ["chrome-headless-shell", "Chromium", "chrome"];
        const stack = existsSync(cache) ? readdirSync(cache).filter((dir) => dir.startsWith("chromium")).sort().reverse().map((dir) => path.join(cache, dir)) : [];
        while (stack.length) {
            const dir = stack.shift();
            for (const entry of readdirSync(dir, { withFileTypes: true })) {
                const full = path.join(dir, entry.name);
                if (entry.isDirectory()) stack.push(full);
                else if (names.includes(entry.name)) return chromium.launch({ executablePath: full });
            }
        }
        throw new Error("No Chromium found. Run: npx playwright install chromium");
    }
}

// Each game is exactly two pages: the sheet, then players and lineups.
const PAGES_PER_GAME = 2;

// Contents rows per column: the first page also carries the heading.
const TOC_ROWS_FIRST = 34, TOC_ROWS = 38;

/** PDF outline (the bookmark sidebar): top-level items with optional children, collapsed by default. */
function addBookmarks(doc, items, destination) {
    const context = doc.context;
    const build = (list, parentRef) => {
        const refs = list.map(() => context.nextRef());
        list.forEach((item, at) => {
            const node = { Title: PDFHexString.fromText(item.title), Parent: parentRef, Dest: destination(item.page) };
            if (at > 0) node.Prev = refs[at - 1];
            if (at < list.length - 1) node.Next = refs[at + 1];
            if (item.children?.length) {
                const children = build(item.children, refs[at]);
                Object.assign(node, { First: children[0], Last: children.at(-1), Count: -item.children.length });
            }
            context.assign(refs[at], context.obj(node));
        });
        return refs;
    };
    const root = context.nextRef();
    const top = build(items, root);
    context.assign(root, context.obj({ Type: "Outlines", First: top[0], Last: top.at(-1), Count: top.length }));
    doc.catalog.set(PDFName.of("Outlines"), root);
    doc.catalog.set(PDFName.of("PageMode"), PDFName.of("UseOutlines"));  // Open with the bookmarks showing.
}

// Letter page height minus the top and bottom margins (0.5in + 0.6in), at 96 CSS px per inch, with a little slack.
const SHEET_HEIGHT_PX = Math.floor((11 - 1.1) * 96) - 8;

const BOOK_CSS = `
    @page { size: Letter; margin: 0.5in 0.5in 0.6in; }
    :root, html { color-scheme: light !important; }
    html, body { margin: 0; background: #fff !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    h2, h3, figcaption, .book-chapter-title { break-after: avoid; }
    .book-sheet { break-before: page; break-inside: avoid; }
    .book-toc-page { break-after: page; }
    .book-cover { break-after: page; }
    figure, table, dl, li { break-inside: avoid; }
`;

async function main() {
    const started = Date.now();
    progress({ state: "starting" });
    const server = await createServer({ root: ROOT, server: { middlewareMode: true, ws: false }, appType: "custom", logLevel: "error" });
    let browser;
    const work = path.join(tmpdir(), `courtside-book-${process.pid}`);
    mkdirSync(work, { recursive: true });
    try {
        const [{ default: css }, book] = await Promise.all([
            server.ssrLoadModule("/src/index.css?inline"), server.ssrLoadModule("/src/components/booklet/BookDocument.jsx"),
        ]);
        const html = (element) => `<!doctype html><html><head><meta charset="utf-8"><style>${css}</style><style>${BOOK_CSS}</style></head>`
            + `<body class="bg-canvas">${renderToStaticMarkup(element)}</body></html>`;

        const index = await getJson("/booklet", { season: options.season });
        const colors = (await getJson("/team-colors").catch(() => null))?.teams || {};
        const firstLetter = (chapter) => chapter.team.trim().toUpperCase()[0];
        const selected = index.chapters.filter((chapter) => (!options.teams || options.teams.has(chapter.team))
            && (!options.letter || firstLetter(chapter) === options.letter));
        if (!selected.length) throw new Error(`No chapters to export for ${options.season}`);
        // The books to build: every letter book into the split folder, or the one book asked for.
        const books = options.splitDir
            ? [...new Set(selected.map(firstLetter).filter((first) => /[A-Z]/.test(first)))].sort().map((letter) => ({
                letter, chapters: selected.filter((chapter) => firstLetter(chapter) === letter), out: path.join(options.splitDir, bookName(letter)) }))
            : [{ letter: options.letter, chapters: selected, out: options.out }];
        const grandTotal = books.reduce((sum, item) => sum + item.chapters.length, 0);
        browser = await launch();
        const tab = await browser.newPage();
        // Lay out at the printed content width (Letter minus 0.5in margins), so measured positions match the PDF.
        await tab.setViewportSize({ width: 720, height: 950 });
        await tab.emulateMedia({ media: "print" });
        const pdf = async (element, file, measure) => {
            await tab.setContent(html(element), { waitUntil: "load" });
            const measured = measure ? await tab.evaluate(measure) : null;
            // One page per game: a sheet that overflows (overtime, long names) is shrunk to fit.
            // The page box is fixed at one page and the content is scaled inside it (CSS zoom does not reliably
            // change where Chrome breaks pages; a transformed child inside a fixed-height box does).
            await tab.evaluate((limit) => document.querySelectorAll(".book-sheet").forEach((sheet) => {
                const height = sheet.scrollHeight;
                if (height <= limit) return;
                const scale = limit / height;
                const inner = document.createElement("div");
                inner.className = sheet.className.replace(/\bbook-sheet\b|\bbooklet-page\b/g, "").trim();
                // Same width (charts grow taller when wider), scaled down and centered.
                inner.style.cssText = `transform: scale(${scale}); transform-origin: top center;`;
                while (sheet.firstChild) inner.appendChild(sheet.firstChild);
                sheet.className = "book-sheet booklet-page";
                sheet.style.cssText = `height: ${limit}px; overflow: hidden;`;
                sheet.appendChild(inner);
            }), SHEET_HEIGHT_PX);
            const bytes = await tab.pdf({ format: "Letter", printBackground: true, preferCSSPageSize: true });
            writeFileSync(file, bytes);
            const count = (await PDFDocument.load(bytes)).getPageCount();
            return measure ? { count, measured } : count;
        };

        let finished = 0;
        const buildBook = async ({ letter, chapters, out }, bookAt) => {
        const gamePages = chapters.reduce((sum, chapter) => sum + chapter.games.length, 0);
        const where = { letter_book: letter, book: bookAt + 1, books: books.length };
        rmSync(work, { recursive: true, force: true });
        mkdirSync(work, { recursive: true });
        // 1. Chapters, one temporary PDF each. A game's page is fetched once even though it appears in two chapters.
        const cache = new Map();
        const parts = [];
        for (const [number, chapter] of chapters.entries()) {
            progress({ state: "rendering", done: finished + number, total: grandTotal, team: chapter.team, ...where });
            const summary = await getJson("/booklet/team", { season: options.season, team: chapter.team }).catch(() => null);
            const pages = {};
            for (const game of chapter.games) {
                if (!cache.has(game.gameid)) cache.set(game.gameid, await getJson(`/booklet/page/${encodeURIComponent(game.gameid)}`).catch(() => null));
                pages[game.gameid] = cache.get(game.gameid);
            }
            const file = path.join(work, `chapter-${String(number).padStart(4, "0")}.pdf`);
            parts.push({ team: chapter.team, record: `${chapter.wins}-${chapter.losses}`, rank: summary?.kenpom?.rank ?? null, file,
                games: chapter.games.map((game) => `${game.date} ${game.venue === "away" ? "at" : "vs"} ${game.opponent}${game.result ? ` (${game.result} ${game.score})` : ""}`),
                pages: await pdf(React.createElement(book.BookChapter, { chapter, summary, pages, season: options.season, colors }), file) });
            // Each game appears in two chapters at most: drop it once both have rendered.
            for (const game of chapter.games) {
                const opponentLater = chapters.slice(number + 1).some((later) => later.games.some((other) => other.gameid === game.gameid));
                if (!opponentLater) cache.delete(game.gameid);
            }
            console.log(`  ${number + 1}/${chapters.length} ${chapter.team}: ${parts.at(-1).pages} pages`);
        }

        // 2. Front matter. The contents page count does not depend on the numbers, so render once to count, then for real.
        progress({ state: "assembling", done: finished + chapters.length, total: grandTotal, ...where });
        const builtAt = new Date().toLocaleString("en-US", { dateStyle: "long", timeStyle: "short" });
        const cover = path.join(work, "cover.pdf"), toc = path.join(work, "toc.pdf");
        await pdf(React.createElement(book.BookCover, { season: options.season, letter, chapters: chapters.length, pages: gamePages, builtAt }), cover);
        // Contents: two columns per page, fixed rows, so each printed page holds a known set of entries.
        const tocPages = (first) => {
            const entries = [];
            let page = first;
            parts.forEach((part, index) => { entries.push({ index, team: part.team, record: part.record, rank: part.rank, page }); page += part.pages; });
            const out = [];
            for (let at = 0, pageIndex = 0; at < entries.length; pageIndex += 1) {
                const rows = pageIndex === 0 ? TOC_ROWS_FIRST : TOC_ROWS;
                out.push([entries.slice(at, at + rows), entries.slice(at + rows, at + 2 * rows)]);
                at += 2 * rows;
            }
            return out;
        };
        // Where each entry sits on its contents page (CSS px from the page's content box), for the clickable links.
        const measureToc = () => [...document.querySelectorAll("[data-toc-page]")].flatMap((section) => {
            const top = section.getBoundingClientRect();
            return [...section.querySelectorAll("[data-toc-entry]")].map((li) => {
                const box = li.getBoundingClientRect();
                return { index: Number(li.dataset.tocEntry), page: Number(section.dataset.tocPage),
                    x: box.left - top.left, y: box.top - top.top, w: box.width, h: box.height };
            });
        });
        const tocCount = await pdf(React.createElement(book.BookToc, { pages: tocPages(9999) }), toc);
        const firstChapterPage = 2 + tocCount;  // 1-based: the cover, the contents, then chapters.
        const { measured: tocBoxes } = await pdf(React.createElement(book.BookToc, { pages: tocPages(firstChapterPage) }), toc, measureToc);

        // 3. Merge and number every page after the cover.
        const merged = await PDFDocument.create();
        merged.setTitle(`Courtside Analytics booklet ${options.season}${letter ? ` · Teams ${letter}` : ""}`);
        for (const file of [cover, toc, ...parts.map((part) => part.file)]) {
            const source = await PDFDocument.load(readFileSync(file));
            (await merged.copyPages(source, source.getPageIndices())).forEach((page) => merged.addPage(page));
        }
        // Clickable contents and an ebook-style bookmark tree (chapters, then each game).
        const pages = merged.getPages();
        let start = firstChapterPage;
        const chapterStarts = parts.map((part) => { const at = start; start += part.pages; return at; });
        const destination = (pageNumber) => merged.context.obj([pages[pageNumber - 1].ref, PDFName.of("XYZ"), PDFNull, PDFNull, PDFNull]);
        for (const box of tocBoxes) {
            const page = pages[1 + box.page];  // Contents pages follow the cover.
            const left = 36 + box.x * 0.75, topY = page.getHeight() - 36 - box.y * 0.75;
            page.node.addAnnot(merged.context.register(merged.context.obj({
                Type: "Annot", Subtype: "Link", Rect: [left, topY - box.h * 0.75, left + box.w * 0.75, topY],
                Border: [0, 0, 0], Dest: destination(chapterStarts[box.index]),
            })));
        }
        addBookmarks(merged, [
            { title: "Contents", page: 2 },
            ...parts.map((part, index) => ({
                title: `${part.team} (${part.record})`, page: chapterStarts[index],
                children: [{ title: "Season profile", page: chapterStarts[index] },
                    ...part.games.map((game, at) => ({ title: game, page: chapterStarts[index] + part.pages - PAGES_PER_GAME * part.games.length + PAGES_PER_GAME * at }))],
            })),
        ], destination);

        const font = await merged.embedFont(StandardFonts.Helvetica);
        merged.getPages().forEach((page, at) => {
            if (at === 0) return;
            const label = `Courtside Analytics booklet · ${options.season}${letter ? ` · Teams ${letter}` : ""}`, number = String(at + 1);
            page.drawText(label, { x: 36, y: 20, size: 8, font, color: rgb(0.45, 0.45, 0.47) });
            page.drawText(number, { x: page.getWidth() - 36 - font.widthOfTextAtSize(number, 9), y: 20, size: 9, font, color: rgb(0.2, 0.2, 0.22) });
        });
        mkdirSync(path.dirname(out), { recursive: true });
        writeFileSync(out, await merged.save());
        finished += chapters.length;
        console.log(`Saved ${merged.getPageCount()} pages to ${out}`);
        return merged.getPageCount();
        };

        let pages = 0;
        for (const [at, item] of books.entries()) pages += await buildBook(item, at);
        const seconds = Math.round((Date.now() - started) / 1000);
        progress({ state: "done", done: grandTotal, total: grandTotal, pages, books: books.length,
            ...(options.splitDir ? { folder: options.splitDir } : { file: options.out }), seconds });
        console.log(`Built ${books.length} book${books.length === 1 ? "" : "s"}, ${pages} pages, in ${seconds}s`);
    } catch (error) {
        progress({ state: "failed", error: String(error.message || error) });
        throw error;
    } finally {
        await browser?.close();
        await server.close();
        rmSync(work, { recursive: true, force: true });
    }
}

main().catch((error) => { console.error(error); process.exit(1); });
