/**
 * The Season Timeline on the TV: the desktop flight's chapters (lib/timeline) as a filmstrip. Moving along the strip
 * changes the stage above it, with the AP poll and title odds as they stood that day beside it, so the season plays
 * back with just left and right. OK opens the chapter's game, or the forecast for what's still projected.
 *
 * It starts on the latest result, with the season's past to the left and what's ahead to the right.
 */
import { useMemo, useState } from "react";
import { useApi } from "../../hooks/useApi";
import { useTimepoint } from "../../hooks/useTimepoint";
import { MatchupColors } from "../../context/TeamColorsContext";
import { formatShortDate } from "../../lib/formatters";
import { boardsAt, pollHistory } from "../../lib/seasonBoards";
import { conferencePath } from "../../lib/seasonFuture";
import { chapters, story } from "../../lib/timeline";
import { pct } from "../forecast";
import { Logo, Message, ScreenTitle, Skeleton, TvLink } from "../ui";

const ahead = (event) => event.status === "Scheduled" || event.status === "Projected";
const when = (event) => `${event.estimated ? "Around " : ""}${formatShortDate(event.date)}`;

function Move({ change, odds }) {
    const value = change == null ? 0 : odds ? Number((change * 100).toFixed(1)) : change;
    if (!value) return <span className="w-9" />;
    return <span className={`w-9 text-right text-[12px] tv-num ${value > 0 ? "text-[var(--color-positive)]" : "text-[var(--color-negative)]"}`}>{value > 0 ? "▲" : "▼"} {Math.abs(value)}</span>;
}

/** The top of the AP poll or the title market on the chapter's day, with how each team moved. */
function Board({ title, snapshot, logos, odds = false }) {
    return <section className="min-w-0">
        <p className="mb-1.5 flex items-baseline justify-between gap-2"><span className="court-display text-[19px] uppercase">{title}</span><span className="text-[12px] text-[var(--tv-dim)]">{snapshot ? formatShortDate(snapshot.date) : ""}</span></p>
        {!snapshot ? <p className="text-[13px] text-[var(--tv-dim)]">{odds ? "No title odds by this date." : "No poll by this date."}</p>
            : <ol>{snapshot.rows.slice(0, 3).map((row, i) => <li key={row.team} className="flex items-center gap-2 py-[2.5px] text-[13.5px]">
                <span className="w-4 text-right text-[12px] tv-num text-[var(--tv-dim)]">{odds ? i + 1 : row.rank}</span>
                <Logo name={row.team} src={logos[row.team]} size={18} />
                <span className="min-w-0 flex-1 truncate">{row.team}</span>
                {odds && <span className="font-semibold tv-num">{pct(row.probability)}</span>}
                <Move change={row.change} odds={odds} />
            </li>)}</ol>}
    </section>;
}

function Stage({ event, logos, boards }) {
    const [away, home] = event.teams.length <= 4 ? event.teams : [];  // The closing outlook lists every team.
    return <MatchupColors a={away} b={home || away} className="block">
        <section className="court-matchup grid h-[234px] grid-cols-[minmax(0,1fr)_252px] rounded-[16px]" style={away ? undefined : { "--viz-away": "var(--color-accent)", "--viz-home": "var(--color-surface)" }}>
            <div className="flex min-w-0 flex-col justify-center px-8 py-5">
                <p className="tv-eyebrow">{when(event)} · {ahead(event) ? "Projected" : event.kind}</p>
                <h2 className="court-display mt-2 line-clamp-2 pr-2 text-[40px] uppercase">{event.title}</h2>
                {event.score && <p className="mt-2 truncate text-[16px] font-semibold tv-num">{event.score}</p>}
                {event.why && <p className="mt-2 line-clamp-2 text-[14.5px] leading-[1.45] text-[var(--tv-muted)]">{event.why}</p>}
                {event.pick ? <p className="mt-3 flex flex-wrap gap-x-5 text-[14.5px]">{event.pick.slice(0, 2).map((side) => <span key={side.team} className="flex items-center gap-2"><Logo name={side.team} src={logos[side.team]} size={24} />{side.team} {side.probability != null && <b className="tv-num">{pct(side.probability)}</b>}</span>)}</p>
                    : event.teams.length > 0 && event.teams.length <= 4 && <p className="mt-3 flex gap-2.5">{event.teams.map((team) => <Logo key={team} name={team} src={logos[team]} size={36} />)}</p>}
            </div>
            <div className="flex flex-col justify-center gap-4 border-l border-[var(--tv-line)] bg-[color-mix(in_srgb,var(--color-canvas)_55%,transparent)] px-5">
                <Board title="AP poll" snapshot={boards.poll} logos={logos} />
                <Board title="Title odds" snapshot={boards.market} logos={logos} odds />
            </div>
        </section>
    </MatchupColors>;
}

function Reel({ data, projection }) {
    const reel = useMemo(() => {
        // The desktop's fork asks you to pick a conference's road; the strip has just the one, straight to the bracket.
        const events = conferencePath(story(data, projection), null).filter((event) => event.junction !== "split");
        return chapters(events).map((index) => events[index]);
    }, [data, projection]);
    const polls = useMemo(() => pollHistory(data.polls), [data.polls]);
    const logos = useMemo(() => {
        const map = { ...data.logos };
        for (const row of [...(projection?.team_odds || []), ...(projection?.field || [])]) if (row.logo_url) map[row.team] = row.logo_url;
        return map;
    }, [data, projection]);
    const now = Math.max(0, reel.findLastIndex((event) => !ahead(event) && event.kind !== "Present"));
    const [at, setAt] = useState(now);
    const event = reel[Math.min(at, reel.length - 1)];
    if (!event) return <Message title="The season hasn’t started">Chapters appear here as games are played.</Message>;
    return <>
        <Stage event={event} logos={logos} boards={boardsAt(event, data.as_of, polls, data.title_history)} />
        <div className="tv-row-scroller !mt-3" data-row-scroll>
            {reel.map((item, index) => <TvLink key={`${item.date}:${item.kind}:${item.title}:${index}`} to={item.gameid ? `/games/${encodeURIComponent(item.gameid)}` : item.status === "Projected" ? "/forecast" : "/rankings"}
                focusKey={`chapter:${index}`} autoFocus={index === now} onFocus={() => setAt(index)}
                className={`tv-card flex h-[92px] w-[176px] flex-none flex-col px-3.5 py-3 ${ahead(item) ? "opacity-80" : ""}`}>
                <span className={`court-label text-[11.5px] ${index === at ? "text-[var(--color-accent)]" : "text-[var(--tv-dim)]"}`}>{when(item)}</span>
                <span className="mt-1.5 line-clamp-2 text-[14px] font-semibold leading-[1.3]">{item.title}</span>
            </TvLink>)}
        </div>
    </>;
}

export default function Timeline() {
    const { season, asOf } = useTimepoint();
    const { data: feed, loading, error, refresh } = useApi("/timeline", { timeline_version: 2 });
    const { data: bracket, loading: bracketLoading } = useApi("/bracket/tournament");
    const data = feed?.season === season && feed.as_of === asOf ? feed : null;
    // As on the desktop: only a projection made from this season's results, none of them after today.
    const model = bracket?.projection;
    const projection = model?.season === season && model.cutoff_date <= asOf && (!model.through_date || model.through_date <= asOf) ? model : null;
    const waiting = (loading && !data) || (bracketLoading && !bracket);
    return <>
        <ScreenTitle title="Season Timeline" caption={data ? `${data.games.length.toLocaleString()} finals so far · move left for the season behind you, right for what’s ahead` : "The season so far, and what’s ahead"} />
        {waiting ? <><Skeleton height={234} /><Skeleton height={92} className="mt-4" /></>
            : !data ? <Message title="Couldn’t load the timeline" onRetry={refresh}>{error || "There’s no timeline for today yet."}</Message>
            : <Reel data={data} projection={projection} />}
    </>;
}
