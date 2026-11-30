/**
 * March Lab on the TV: the Film room (your assignments: save a game or discard it, as on the Mac), the saved games to
 * watch (sorted by marquee, date, or team), the ones watched, and the teams being tracked.
 *
 * Every game has Watch with Pivot right on its card (a replay from the start), so the score stays hidden: the game
 * page, which shows it, is behind "Box score". Marking a game watched (or back to saved) is here too. After a choice
 * that takes a game off the list, the same button on the game that moves up takes focus, so OK can keep going.
 *
 * Saved games come from the copy the Mac app keeps on its server (lib/notebookSync.js) while the Mac is on, and
 * otherwise from the copy the TV app keeps (native.js). The Film room and every change need the Mac (choices go back
 * to its March Lab through the server's inbox, within seconds), so they show while the Mac is connected.
 */
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDownUp, BookmarkPlus, Check, ListChecks, Play, Undo2, X } from "lucide-react";
import { useApi } from "../../hooks/useApi";
import { formatDate } from "../../lib/formatters";
import { activeNotebook, gameEntry, gameTeams, watchedGames } from "../../lib/marchNotebook";
import { hydrateFilm, selectFilmQueue } from "../../lib/marchQueue";
import { sortSaved } from "../../lib/gameSort";
import { reveal } from "../../lib/tvRemote";
import { sendData } from "../../services/apiClient";
import { networks } from "../tvGames";
import { nativeNotebook } from "../native";
import { useWatch } from "../useWatch";
import { Logo, MacPrompt, Message, ScreenTitle, Skeleton, Tabs, TvButton, TvLink } from "../ui";

const SORTS = [["marquee", "Marquee"], ["date", "Date"], ["team", "Team"]];
const PAGE = 10;

const gamePath = (gameid) => `/games/${encodeURIComponent(gameid)}`;

/** Watch with Pivot for a past game (a replay from the start), with its own "find your Mac" prompt. */
function WatchButton({ game, focusKey }) {
    const { canWatch, busy, watch, note, prompt, cancel } = useWatch(game, "final");
    if (!canWatch) return null;
    return <>
        <TvButton primary focusKey={focusKey} onClick={watch} disabled={busy}><Play aria-hidden="true" size={16} fill="currentColor" />Watch with Pivot</TvButton>
        {note && <div role="status" className="tv-toast">{note}</div>}
        <MacPrompt prompt={prompt} onCancel={cancel} />
    </>;
}

/** A game row: the matchup on the left (no score), the choices on the right. */
function GameRow({ game, logos, lines, children }) {
    const [away, home] = gameTeams(game);
    return <article className="tv-card flex gap-6 px-6 py-5">
        <div className="min-w-0 flex-1">
            <p className="text-[13px] font-semibold text-[var(--tv-muted)]">{[formatDate(game.date), networks(game), game.neutral_site ? "Neutral floor" : null].filter(Boolean).join(" · ")}</p>
            {[["away", away], ["home", home]].map(([side, name]) => <div key={side} className="mt-3 flex items-start gap-3">
                <Logo name={name} src={game[`${side}_logo`] || logos[name]} size={34} />
                <div className="min-w-0 flex-1">
                    <p className="truncate text-[17px] font-semibold">{name}{lines?.[side] && <span className="ml-2 text-[13px] font-medium tv-num text-[var(--tv-dim)]">{lines[side].ranks}</span>}</p>
                    {lines?.[side]?.labels?.length > 0 && <p className="mt-1 flex flex-wrap gap-1.5">{lines[side].labels.map((label) => <span key={label} className="rounded-full bg-[var(--tv-surface-2)] px-2.5 py-0.5 text-[12px] text-[var(--tv-muted)]">{label}</span>)}</p>}
                </div>
            </div>)}
            {game.question && <p className="mt-3 line-clamp-2 text-[13.5px] leading-5 text-[var(--tv-dim)]">{game.question}</p>}
            {game.notes && <p className="mt-1.5 line-clamp-1 text-[13px] italic text-[var(--tv-muted)]">“{game.notes}”</p>}
        </div>
        <div className="flex w-[210px] flex-none flex-col justify-center gap-2.5">{children}</div>
    </article>;
}

/** The Film room's detail for each team: KenPom, offense and defense ranks, and playing style. */
function filmLines(game) {
    return Object.fromEntries(["away", "home"].map((side) => {
        const profile = game.team_profiles?.[game[`${side}_team`]];
        const ranks = [game[`${side}_kenpom_rank`] && `KenPom #${game[`${side}_kenpom_rank`]}`, profile?.off_rating_rank && `Off #${profile.off_rating_rank}`, profile?.def_rating_rank && `Def #${profile.def_rating_rank}`].filter(Boolean).join(" · ");
        return [side, { ranks, labels: (profile?.style?.labels || []).slice(0, 4) }];
    }));
}

function BoxScore({ game, focusKey }) {
    return game.gameid ? <TvLink to={gamePath(game.gameid)} focusKey={focusKey} className="tv-button"><ListChecks aria-hidden="true" size={17} />Box score</TvLink> : null;
}

function Team({ entry, logos }) {
    return <TvLink to={`/teams/${encodeURIComponent(entry.team)}`} focusKey={`lab:${entry.id}`} className="tv-card flex items-center gap-4 px-5 py-4">
        <Logo name={entry.team} src={logos[entry.team]} size={40} />
        <span className="min-w-0 flex-1">
            <span className="block truncate text-[17px] font-semibold">{entry.team}</span>
            <span className="block truncate text-[13px] text-[var(--tv-dim)]">{entry.conference}</span>
        </span>
    </TvLink>;
}

export default function MarchLab() {
    const [params, setParams] = useSearchParams();
    // Fresh copies each time the screen opens (not cached ones), so changes made on the Mac show up.
    const [opened] = useState(() => Date.now());
    const { data: fromMac, loading: macLoading, error } = useApi("/march/notebook", { fresh: opened });
    const { data: lab } = useApi("/march-lab");  // The Film room's picks: only from the Mac.
    const [onTv] = useState(() => nativeNotebook());
    // This visit's choices, shown at once (the Mac takes them from the server's inbox).
    const [chosen, setChosen] = useState({ saved: {}, discarded: [], watched: {} });
    const [limit, setLimit] = useState(PAGE);
    const [note, setNote] = useState(null);
    const refocus = useRef(null);  // After a game leaves the list: { prefix, index } of the button to focus next.
    const data = fromMac || onTv;
    const loading = macLoading && !onTv;
    const entries = Object.fromEntries(Object.entries({ ...(data?.entries || {}), ...chosen.saved }).map(([id, entry]) =>
        [id, id in chosen.watched ? { ...entry, watched: chosen.watched[id] } : entry]));
    const discarded = [...(data?.discarded || []), ...chosen.discarded];
    // Saved games don't always carry logos: the team list has them.
    const { data: teamList } = useApi("/teams");
    const logos = Object.fromEntries((Array.isArray(teamList) ? teamList : []).map((team) => [team.team, team.logo_url]));

    const sort = SORTS.some(([key]) => key === params.get("sort")) ? params.get("sort") : "marquee";
    const reverse = params.get("reverse") === "1";
    const setParam = (key, value, fallback) => setParams((current) => {
        const next = new URLSearchParams(current);
        if (value === fallback) next.delete(key); else next.set(key, value);
        return next;
    }, { replace: true });

    const film = lab ? selectFilmQueue(lab, entries, discarded).map((game) => hydrateFilm(game, lab)) : [];
    const toWatch = sortSaved(Object.values(activeNotebook(entries)).filter((entry) => entry.kind === "game"), sort, reverse);
    const watched = watchedGames(entries);
    const teams = Object.values(entries).filter((entry) => entry.kind === "team").sort((a, b) => a.team.localeCompare(b.team));
    const tabs = [...(lab ? [["film", `Film room · ${film.length}`]] : []), ["watch", `To watch · ${toWatch.length}`], ["watched", `Watched · ${watched.length}`], ["teams", `Teams · ${teams.length}`]];
    const tab = tabs.some(([key]) => key === params.get("tab")) ? params.get("tab") : "watch";
    const list = tab === "watched" ? watched : toWatch;
    const season = lab?.season || data?.season;
    const caption = fromMac || !onTv?.updated_at ? "Your film, saved games, and teams, from March Lab on the Mac"
        : `Your saved games and teams, as of ${formatDate(onTv.updated_at)} (the Mac is off)`;

    // The game that moved up takes focus on the same button, so OK can keep going down the list.
    useEffect(() => {
        const next = refocus.current;
        if (!next) return;
        refocus.current = null;
        const buttons = [...document.querySelectorAll(`[data-focus-key^="${next.prefix}"]`)];
        const target = buttons[Math.min(next.index, buttons.length - 1)];
        if (target) { target.focus({ preventScroll: true }); reveal(target); }
    });

    const tell = (text) => { setNote(text); setTimeout(() => setNote(null), 2500); };
    const send = async (body) => {
        try { await sendData("/march/notebook/action", { body: { season, ...body } }); }
        catch (problem) { tell(`Couldn’t reach your Mac: ${problem.message}`); }
    };
    const filmChoice = (game, action, index) => {
        const entry = gameEntry(game);
        refocus.current = { prefix: "film-save:", index };
        setChosen((current) => action === "save"
            ? { ...current, saved: { ...current.saved, [entry.id]: entry } }
            : { ...current, discarded: [...current.discarded, entry.id] });
        tell(action === "save" ? `Saved ${entry.title}` : `Discarded ${entry.title}`);
        send(action === "save" ? { action, entry } : { action, id: entry.id });
    };
    const markWatched = (entry, value, index) => {
        refocus.current = { prefix: value ? "lab-watched:" : "lab-unwatch:", index };
        setChosen((current) => ({ ...current, watched: { ...current.watched, [entry.id]: value } }));
        tell(value ? `Moved ${entry.title} to Watched` : `Moved ${entry.title} back to saved`);
        send({ action: "watched", id: entry.id, watched: value });
    };
    const canChange = Boolean(fromMac);  // Changes go to the Mac: not while the TV shows its own copy.

    return <>
        <ScreenTitle title="March Lab" caption={caption} />
        {loading && !data ? <Skeleton height={300} />
            : error && !data ? <Message title="Couldn’t load your saved games">{error}</Message>
            : <>
                <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
                    <Tabs label="March Lab" value={tab} onChange={(key) => { setParam("tab", key, "watch"); setLimit(PAGE); }} options={tabs} focusPrefix="lab" />
                    {tab === "watch" && toWatch.length > 1 && <div className="flex items-center gap-2">
                        <Tabs label="Sort saved games" value={sort} onChange={(key) => setParam("sort", key, "marquee")} options={SORTS} focusPrefix="labsort" />
                        <TvButton focusKey="labsort:reverse" aria-pressed={reverse} onClick={() => setParam("reverse", reverse ? "0" : "1", "0")} className={reverse ? "!text-[var(--color-accent)]" : ""}><ArrowDownUp aria-hidden="true" size={17} />Reverse</TvButton>
                    </div>}
                </div>
                {tab === "film" ? (!film.length
                    ? <Message title="No film left to assign">You’ve been through every available game with both teams in the KenPom top 150. More come as games finish.</Message>
                    : <div className="flex flex-col gap-3">
                        {film.slice(0, limit).map((game, index) => {
                            const id = gameEntry(game).id;
                            return <GameRow key={id} game={game} logos={logos} lines={filmLines(game)}>
                                <TvButton focusKey={`film-save:${id}`} onClick={() => filmChoice(game, "save", index)}><BookmarkPlus aria-hidden="true" size={18} />Save</TvButton>
                                <WatchButton game={game} focusKey={`film-watch:${id}`} />
                                <TvButton focusKey={`film-discard:${id}`} onClick={() => filmChoice(game, "discard", index)}><X aria-hidden="true" size={18} />Discard</TvButton>
                                <BoxScore game={game} focusKey={`film-box:${id}`} />
                            </GameRow>;
                        })}
                        {film.length > limit && <div className="mt-2 flex justify-center"><TvButton focusKey="film-more" onClick={() => setLimit((value) => value + PAGE)}>More assignments · {film.length - limit} left</TvButton></div>}
                    </div>)
                    : tab === "teams" ? (!teams.length ? <Message title="No teams tracked" />
                        : <div className="tv-grid grid-cols-2">{teams.map((entry) => <Team key={entry.id} entry={entry} logos={logos} />)}</div>)
                    : !Object.keys(entries).length ? <Message title="Nothing saved yet">Save games in the Film room, here or on the Mac, and they’ll be here to watch.</Message>
                    : !list.length ? <Message title={tab === "watched" ? "Nothing watched yet" : "All caught up"} />
                    : <div className="flex flex-col gap-3">
                            {list.slice(0, limit).map((entry, index) => <GameRow key={entry.id} game={entry} logos={logos}>
                                <WatchButton game={entry} focusKey={`lab-watch:${entry.id}`} />
                                {canChange && (tab === "watched"
                                    ? <TvButton focusKey={`lab-unwatch:${entry.id}`} onClick={() => markWatched(entry, false, index)}><Undo2 aria-hidden="true" size={17} />Back to saved</TvButton>
                                    : <TvButton focusKey={`lab-watched:${entry.id}`} onClick={() => markWatched(entry, true, index)}><Check aria-hidden="true" size={18} />Watched</TvButton>)}
                                <BoxScore game={entry} focusKey={`lab-box:${entry.id}`} />
                            </GameRow>)}
                            {list.length > limit && <div className="mt-2 flex justify-center"><TvButton focusKey="lab-more" onClick={() => setLimit((value) => value + PAGE)}>More games · {list.length - limit} left</TvButton></div>}
                        </div>}
            </>}
        {note && <div role="status" className="tv-toast">{note}</div>}
    </>;
}
