/** Every game on a day: swipe along the days, then live, upcoming, and final games. */
import { useEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { sortGames } from "../../lib/gameSort";
import { formatDate } from "../../lib/formatters";
import { dayLabel, dayStrip, stillToCome } from "../../tv/tvGames";
import { Empty, GameList, ScoreStatus, Section, Skeleton, Title } from "../ui";

export default function Games({ today }) {
    const [params, setParams] = useSearchParams();
    const date = params.get("date") || today;
    const strip = dayStrip(today, 10, 10);
    const selected = useRef(null);
    useEffect(() => { selected.current?.scrollIntoView({ inline: "center", block: "nearest" }); }, [date]);
    const { data, loading, error, refresh } = useApi("/games/day", { date }, { refreshInterval: date === today ? 60000 : 0 });
    const live = sortGames(data?.in_progress || [], "marquee");
    const upcoming = sortGames(stillToCome(data?.scheduled, { date, today }), "time");
    const finals = sortGames(data?.games || [], "marquee");
    const counts = [[live.length, "live"], [upcoming.length, "upcoming"], [finals.length, "final"]].filter(([count]) => count);
    return <>
        <Title title="Games" sub={`${formatDate(date)}${counts.length ? ` · ${counts.map(([count, label]) => `${count} ${label}`).join(" · ")}` : ""}`} />
        <div role="tablist" aria-label="Day" className="ph-chips">
            {strip.map((day) => {
                const { top, bottom } = dayLabel(day, today);
                return <button key={day} ref={day === date ? selected : undefined} type="button" role="tab" aria-selected={day === date}
                    className="ph-chip ph-tall" onClick={() => setParams(day === today ? {} : { date: day }, { replace: true })}>
                    <span className="court-label text-[11.5px]">{top}</span><small>{bottom}</small>
                </button>;
            })}
        </div>
        {date === today && <ScoreStatus className="mt-4 px-0.5" />}
        {loading && !data ? <Skeleton height={400} className="mt-6" />
            : error && !data ? <Empty title="Couldn’t load this day" onRetry={refresh}>{error}</Empty>
            : !counts.length ? <Empty title="No games this day" />
            : <>
                {live.length > 0 && <Section title={<span className="ph-live inline-flex items-center"><span aria-hidden="true" className="ph-live-dot" />Live</span>}><GameList games={live} /></Section>}
                {upcoming.length > 0 && <Section title="Upcoming"><GameList games={upcoming} /></Section>}
                {finals.length > 0 && <Section title="Final"><GameList games={finals} /></Section>}
            </>}
    </>;
}
