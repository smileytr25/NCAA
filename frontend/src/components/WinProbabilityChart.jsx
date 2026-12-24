import { useId, useRef, useState } from "react";
import { fromSide, gameClock, marketAt, marketFromSide } from "../lib/winProbability";

/*
 * Win probability through a game: one step line (it only moves when someone scores), filled toward 50% in each
 * team's color with a gradient that deepens toward certainty, and the three biggest swings marked. ``us`` is drawn
 * on top. ``compact`` is the static print size for the booklet (no hover layer, which a printed page cannot use);
 * ``hero`` is the game page's large version: a headline number, team logos, and the time still to play shaded.
 * ``series.market`` (Kalshi's price on the same clock, when the game had a market) is drawn dashed behind it.
 */

const US = "var(--viz-away)";
const THEM = "var(--viz-home)";
const INK = "var(--color-slate-100)";
const MUTED = "var(--color-slate-500)";
const GRID = "var(--color-line)";
const SURFACE = "var(--color-surface)";
const LIVE = "var(--color-live)";
const MARKET = "var(--color-slate-400)";

const percent = (p) => `${Math.round(p * 100)}%`;
/** Whoever is favored at ``p`` (``side``'s chance) and their chance: 45% for one side reads as 55% for the other. */
const favored = (p, side, them) => (p >= 0.5 ? [side, p] : [them, 1 - p]);
const clipText = (text, size) => (text.length > size ? `${text.slice(0, size - 1).trimEnd()}…` : text);

function Swing({ before, point, index, us }) {
    return <li className="flex gap-2">
        <span className="tabular-nums text-slate-500">{index + 1}.</span>
        <span><span className="tabular-nums text-slate-400">{gameClock(point.t)} · {point.us}–{point.them}</span>{" "}
            <span className="text-slate-200">{point.text}</span>{" "}
            <span className="tabular-nums text-slate-400">({us} {percent(before.p)} → {percent(point.p)})</span></span>
    </li>;
}

/**
 * The winner of a finished game and their lowest chance along the way (a settled game is 100%, which says nothing),
 * or null while the game is on or when the final score is tied (no winner on the chart).
 */
function result(points, side, them, live) {
    const last = points.at(-1);
    if (live || last.us === last.them) return null;
    const won = last.us > last.them;
    const low = Math.min(...points.map((point) => (won ? point.p : 1 - point.p)));
    return { winner: won ? side : them, low };
}

function Headline({ side, them, last, logos, live, final }) {
    const leader = final ? final.winner : last.p >= 0.5 ? side : them;
    const share = last.p >= 0.5 ? last.p : 1 - last.p;
    const logo = logos?.[leader];
    return <div className="flex items-center gap-3">
        {logo && <img src={logo} alt="" className="h-10 w-10 shrink-0 object-contain" />}
        {final ? <div>
            <p className="text-[12px] font-medium uppercase tracking-[0.06em] text-slate-500">Final</p>
            <p className="text-[26px] font-semibold leading-8 tracking-[-0.02em] text-slate-100">{leader} won <span className="text-[15px] font-medium tracking-normal text-slate-400">· lowest chance <span className="tabular-nums">{percent(final.low)}</span></span></p>
        </div> : <div>
            <p className="text-[12px] font-medium uppercase tracking-[0.06em] text-slate-500">{live ? "Chance to win now" : "Chance to win"}</p>
            <p className="text-[26px] font-semibold leading-8 tracking-[-0.02em] text-slate-100"><span className="tabular-nums">{percent(share)}</span> <span className="text-[17px] font-medium text-slate-300">{leader}</span></p>
        </div>}
    </div>;
}

export default function WinProbabilityChart({ series, us, compact = false, hero = false, logos }) {
    const clip = useId().replaceAll(":", "");
    const svgRef = useRef(null);
    const [hover, setHover] = useState(null);
    if (!series?.points?.length) return null;
    const side = us && [series.away, series.home].includes(us) ? us : series.away;
    const them = side === series.away ? series.home : series.away;
    const points = fromSide(series, side);
    const market = compact ? [] : marketFromSide(series, side);
    const last = points.at(-1);
    const final = result(points, side, them, series.live);
    const total = series.game_seconds || 2400;

    const W = 720, H = compact ? 92 : hero ? 290 : 220, padL = hero ? 30 : 34, padR = compact ? 10 : hero ? 54 : 44, padT = 10, padB = 18;
    const x = (t) => padL + (Math.min(t, total) / total) * (W - padL - padR);
    const y = (p) => padT + (1 - p) * (H - padT - padB);
    // Step-after: the probability holds until the next score.
    const steps = points.flatMap((point, i) => (i ? [[point.t, points[i - 1].p], [point.t, point.p]] : [[point.t, point.p]]));
    if (!series.live || last.t < total) steps.push([series.live ? last.t : total, last.p]);
    const line = steps.map(([t, p], i) => `${i ? "L" : "M"}${x(t).toFixed(1)},${y(p).toFixed(1)}`).join(" ");
    const endT = steps.at(-1)[0];
    const area = `${line} L${x(endT).toFixed(1)},${y(0.5).toFixed(1)} L${x(0).toFixed(1)},${y(0.5).toFixed(1)} Z`;
    const dividers = [1200, ...Array.from({ length: Math.max(0, (series.periods || 2) - 2) }, (_, i) => 2400 + 300 * i)];
    const swings = (series.swings || []).filter((i) => points[i] && points[i - 1]);
    const marketLine = market.length > 1 ? market.map((m, i) => `${i ? "L" : "M"}${x(m.t).toFixed(1)},${y(m.p).toFixed(1)}`).join(" ") : null;

    const onMove = (event) => {
        const box = svgRef.current?.getBoundingClientRect();
        if (!box) return;
        const t = ((event.clientX - box.left) / box.width * W - padL) / (W - padL - padR) * total;
        let index = 0;
        for (let i = 0; i < points.length; i += 1) if (points[i].t <= t) index = i;
        setHover({ index, left: (x(points[index].t) / W) * 100, t: Math.max(0, Math.min(total, t)) });
    };
    const shown = hover ? points[hover.index] : null;
    const shownMarket = hover && marketLine ? marketAt(market, hover.t) : null;
    const summary = `${side} win probability: ${percent(points[0].p)} at tipoff, ${final ? `${final.winner} won (lowest chance ${percent(final.low)})` : `${series.live ? "now" : "latest"} ${percent(last.p)}`}`;
    const logoSize = hero ? 18 : 0;
    const label = (team, atY) => <g>
        {hero && logos?.[team] && <image href={logos[team]} x={padL + 4} y={atY - 13} width={logoSize} height={logoSize} />}
        <text x={padL + 4 + (hero && logos?.[team] ? logoSize + 5 : 0)} y={atY} fontSize={compact ? 9 : 10.5} fontWeight={hero ? 600 : 400} fill={INK}>{team} wins</text>
    </g>;

    return <figure className="min-w-0">
        {hero && <div className="mb-3 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
            <Headline side={side} them={them} last={last} logos={logos} live={series.live} final={final} />
            <p className="text-[13px] tabular-nums text-slate-400">At tipoff: {points[0].p >= 0.5 ? side : them} {percent(Math.max(points[0].p, 1 - points[0].p))}{marketLine && market[0].t === 0 ? ` · ${series.market_source || "Market"} ${favored(market[0].p, side, them)[0]} ${percent(favored(market[0].p, side, them)[1])}` : ""}</p>
        </div>}
        {!compact && !hero && <figcaption className="mb-1 flex flex-wrap items-baseline justify-between gap-x-3 text-[13px]">
            <span className="font-medium text-slate-200">Win probability{series.live ? <span className="ml-2 font-semibold text-[#ff8a82]">Live</span> : null}</span>
            <span className="tabular-nums text-slate-400">Tipoff: {side} {percent(points[0].p)} · {final ? `${final.winner} won (low ${percent(final.low)})` : `${series.live ? "Now" : "Latest"}: ${side} ${percent(last.p)}`}</span>
        </figcaption>}
        <div className="relative">
            <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="w-full touch-none" role="img" aria-label={summary}
                onPointerMove={compact ? undefined : onMove} onPointerLeave={compact ? undefined : () => setHover(null)}>
                <defs>
                    <linearGradient id={`${clip}-fill`} gradientUnits="userSpaceOnUse" x1="0" y1={y(1)} x2="0" y2={y(0)}>
                        <stop offset="0" stopColor={US} stopOpacity={compact ? 0.55 : 0.9} />
                        <stop offset="0.5" stopColor={US} stopOpacity={compact ? 0.2 : 0.35} />
                        <stop offset="0.5" stopColor={THEM} stopOpacity={compact ? 0.2 : 0.35} />
                        <stop offset="1" stopColor={THEM} stopOpacity={compact ? 0.55 : 0.9} />
                    </linearGradient>
                    <pattern id={`${clip}-ahead`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                        <line x1="0" y1="0" x2="0" y2="6" stroke={GRID} strokeWidth="2" />
                    </pattern>
                </defs>
                {series.live && !compact && endT < total && <g>
                    <rect x={x(endT)} y={padT} width={x(total) - x(endT)} height={H - padT - padB} fill={`url(#${clip}-ahead)`} />
                    {x(total) - x(endT) > 70 && <text x={(x(endT) + x(total)) / 2} y={y(0.5) - 6} fontSize="10" textAnchor="middle" fill={MUTED}>{gameClock(endT).split(" ")[1]} to play in the {gameClock(endT).startsWith("1H") ? "half" : gameClock(endT).startsWith("OT") ? "OT" : "game"}</text>}
                </g>}
                {[0.25, 0.75].map((p) => <line key={p} x1={padL} x2={W - padR} y1={y(p)} y2={y(p)} stroke={GRID} strokeWidth="1" />)}
                {dividers.map((t) => t < total && <line key={t} x1={x(t)} x2={x(t)} y1={padT} y2={H - padB} stroke={MUTED} strokeDasharray="2 3" strokeWidth="1" />)}
                <path d={area} fill={`url(#${clip}-fill)`} />
                <line x1={padL} x2={W - padR} y1={y(0.5)} y2={y(0.5)} stroke={MUTED} strokeWidth="1.2" />
                {marketLine && <path d={marketLine} fill="none" stroke={MARKET} strokeWidth="1.5" strokeDasharray="4 3" strokeLinejoin="round" opacity="0.9" />}
                <path d={line} fill="none" stroke={INK} strokeWidth={compact ? 1.5 : 2} strokeLinejoin="round" />
                {swings.map((i, n) => <g key={i}>
                    <circle cx={x(points[i].t)} cy={y(points[i].p)} r={compact ? 4.5 : 6.5} fill={INK} stroke={SURFACE} strokeWidth="2" />
                    <text x={x(points[i].t)} y={y(points[i].p) + (compact ? 3 : 3.5)} fontSize={compact ? 6.5 : 8.5} fontWeight="700" textAnchor="middle" fill={SURFACE}>{n + 1}</text>
                </g>)}
                {series.live && !compact && <g>
                    <circle className="wp-ping" cx={x(endT)} cy={y(last.p)} r="5" fill={LIVE} />
                    <circle cx={x(endT)} cy={y(last.p)} r="4.5" fill={LIVE} stroke={SURFACE} strokeWidth="2" />
                </g>}
                {["100%", "50%", "100%"].map((text, i) => <text key={i} x={padL - 4} y={y(1 - i * 0.5) + 3} fontSize="9" textAnchor="end" fill={MUTED}>{text}</text>)}
                {label(side, padT + (hero ? 14 : 10))}
                {compact && <text x={W - padR} y={padT + 10} fontSize="9" textAnchor="end" fill={MUTED}>{`Win probability · tipoff ${side} ${percent(points[0].p)} · ${final ? `${final.winner} won, low ${percent(final.low)}` : `latest ${percent(last.p)}`}`}</text>}
                {label(them, H - padB - (hero ? 6 : 4))}
                <text x={x(0)} y={H - 4} fontSize="9" fill={MUTED}>Tip</text>
                <text x={x(1200)} y={H - 4} fontSize="9" textAnchor="middle" fill={MUTED}>Half</text>
                {(series.periods || 2) > 2 && <text x={x(2400)} y={H - 4} fontSize="9" textAnchor="middle" fill={MUTED}>OT</text>}
                <text x={x(total)} y={H - 4} fontSize="9" textAnchor="end" fill={MUTED}>{series.live ? "" : "Final"}</text>
                {!compact && !final && <text x={x(endT) + 10} y={Math.min(Math.max(y(last.p) + 4, padT + 12), H - padB - 2)} fontSize={hero ? 12 : 11} fontWeight="600" fill={INK}>{percent(favored(last.p, side, them)[1])}</text>}
                {shown && <>
                    <line x1={x(shown.t)} x2={x(shown.t)} y1={padT} y2={H - padB} stroke={MUTED} strokeWidth="1" />
                    <circle cx={x(shown.t)} cy={y(shown.p)} r="5" fill={INK} stroke={SURFACE} strokeWidth="2" />
                </>}
            </svg>
            {shown && <div role="status" className="pointer-events-none absolute top-1 z-10 w-72 rounded-lg bg-raised px-3 py-2 text-[12px] leading-[17px] shadow-lg ring-1 ring-line"
                style={hover.left > 60 ? { right: `${100 - hover.left + 1.5}%` } : { left: `${hover.left + 1.5}%` }}>
                <p className="whitespace-nowrap tabular-nums text-slate-400">{shown.t === 0 ? "Tipoff" : gameClock(shown.t)} · {side} {shown.us}–{shown.them} {them}</p>
                <p className="font-semibold tabular-nums text-slate-100">{favored(shown.p, side, them)[0]} {percent(favored(shown.p, side, them)[1])}</p>
                {shownMarket && <p className="tabular-nums text-slate-400">{series.market_source || "Market"}: {favored(shownMarket.p, side, them)[0]} {percent(favored(shownMarket.p, side, them)[1])}</p>}
                {shown.t > 0 && shown.text && <p className="text-slate-300">{shown.text}</p>}
            </div>}
        </div>
        {compact && swings.length > 0 && <p className="truncate text-[9px] leading-[12px] text-slate-400">
            <span className="font-semibold text-slate-200">Swings: </span>
            {swings.map((i, n) => `${n + 1}. ${gameClock(points[i].t)} ${clipText(points[i].text, 34)} (${percent(points[i - 1].p)}→${percent(points[i].p)})`).join(" · ")}
        </p>}
        {!compact && swings.length > 0 && <>
            {hero && <p className="mt-3 text-[12px] font-medium uppercase tracking-[0.06em] text-slate-500">Biggest swings</p>}
            <ol className="mt-1.5 space-y-0.5 text-[12.5px] leading-5">
                {swings.map((i, n) => <Swing key={i} before={points[i - 1]} point={points[i]} index={n} us={side} />)}
            </ol>
        </>}
        {!compact && marketLine && <p className="mt-1.5 text-[11.5px] leading-4 text-slate-500">Dashed line: {series.market_source || "the market"}’s price.</p>}
    </figure>;
}
