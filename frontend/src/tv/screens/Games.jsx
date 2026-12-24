/** Every game on a day: a strip of days (moving across it changes the day), then live, upcoming, and final games. */
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { sortGames } from "../../lib/gameSort";
import { formatDate } from "../../lib/formatters";
import { dayLabel, dayStrip, stillToCome } from "../tvGames";
import { GameTile, LiveDot, Message, ScoreStatus, ScreenTitle, Skeleton } from "../ui";

function Section({ title, games }) {
    if (!games.length) return null;
    return <section className="mt-8">
        <h2 className="tv-heading court-slash mb-3">{title}</h2>
        <div className="tv-grid grid-cols-3">{games.map((game) => <GameTile key={game.gameid} game={game} />)}</div>
    </section>;
}

export default function Games({ today }) {
    const [params, setParams] = useSearchParams();
    const date = params.get("date") || today;
    const [focused, setFocused] = useState(date);
    const strip = dayStrip(today, 10, 10);
    const timer = useRef(null);
    useEffect(() => () => clearTimeout(timer.current), []);
    // Moving along the strip only loads a day once you stop on it.
    const choose = (day) => {
        setFocused(day);
        clearTimeout(timer.current);
        timer.current = setTimeout(() => setParams(day === today ? {} : { date: day }, { replace: true }), 350);
    };
    const { data, loading, error, refresh } = useApi("/games/day", { date }, { refreshInterval: date === today ? 60000 : 0 });
    const live = sortGames(data?.in_progress || [], "marquee");
    const upcoming = sortGames(stillToCome(data?.scheduled, { date, today }), "time");
    const finals = sortGames(data?.games || [], "marquee");
    const counts = [[live.length, "live"], [upcoming.length, "upcoming"], [finals.length, "final"]].filter(([count]) => count);

    return <>
        <ScreenTitle title="Games" caption={`${formatDate(date)}${counts.length ? ` · ${counts.map(([count, label]) => `${count} ${label}`).join(" · ")}` : ""}`} />
        <div role="tablist" aria-label="Day" className="tv-row-scroller">
            {strip.map((day) => {
                const { top, bottom } = dayLabel(day, today);
                return <button key={day} type="button" role="tab" aria-selected={day === focused} className="tv-chip tv-focusable"
                    data-focus-key={`day:${day}`} data-autofocus={day === date ? "" : undefined}
                    onFocus={() => day !== focused && choose(day)} onClick={() => choose(day)}>
                    <span className="court-label text-[11.5px]">{top}</span><small>{bottom}</small>
                </button>;
            })}
        </div>
        {date === today && <ScoreStatus className="mt-5" />}
        {loading && !data ? <div className="tv-grid mt-8 grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} height={128} />)}</div>
            : error && !data ? <Message title="Couldn’t load this day" onRetry={refresh}>{error}</Message>
            : !counts.length ? <Message title="No games this day">Move along the days above to find some.</Message>
            : <>
                <Section title={<span className="inline-flex items-center gap-2.5"><LiveDot />Live</span>} games={live} />
                <Section title="Upcoming" games={upcoming} />
                <Section title="Final" games={finals} />
            </>}
    </>;
}
