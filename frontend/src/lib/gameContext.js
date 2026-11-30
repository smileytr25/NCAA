// Words for the game page's context panel (``/api/games/:id/context``): the market, T-Rank, travel and officials.
// Pure functions, so the panel only lays them out (tested in gameContext.test.js).

const signed = (value) => (value > 0 ? `+${value}` : value < 0 ? `−${Math.abs(value)}` : "0");
const pct = (p) => `${Math.round(p * 100)}%`;

/** "Duke −6.5" for the favorite of an away-team spread (negative: the away team is favored); "Pick'em" at 0. */
export function lineText(awaySpread, away, home) {
    if (awaySpread == null || !Number.isFinite(awaySpread)) return null;
    if (awaySpread === 0) return "Pick’em";
    return awaySpread < 0 ? `${away} −${Math.abs(awaySpread)}` : `${home} −${awaySpread}`;
}

/** The away team's chance as "Duke 66%" for whoever is favored. */
export function chanceText(awayProbability, away, home) {
    if (awayProbability == null || !Number.isFinite(awayProbability)) return null;
    return awayProbability >= 0.5 ? `${away} ${pct(awayProbability)}` : `${home} ${pct(1 - awayProbability)}`;
}

/** Rows for the "lines" table: one per source that has a number, in the same away-spread terms. */
export function lineRows(context) {
    if (!context) return [];
    const { away_team: away, home_team: home } = context;
    const rows = [];
    const add = (label, spread, total, probability, note) => {
        if (spread == null && total == null && probability == null) return;
        rows.push({ label, line: lineText(spread, away, home), total: total ?? null, chance: chanceText(probability, away, home), note });
    };
    const market = context.market;
    if (market) {
        const books = market.books ? `${market.books} book${market.books === 1 ? "" : "s"}` : null;
        add("Market", market.away_spread ?? market.spread?.[away], market.total, market.win_probability?.[away],
            [books, market.probability_source === "spread" ? "chance from the spread" : null].filter(Boolean).join(" · ") || null);
    }
    if (context.kalshi?.away_probability != null) add("Kalshi", null, null, context.kalshi.away_probability, context.live ? "live price" : "current price");
    if (context.model) add("Courtside", context.model.spread, context.model.total, context.model.win_probability, "our forecast");
    if (context.torvik) add("T-Rank", context.torvik.spread, context.torvik.total, context.torvik.win_probability, `ratings through ${context.torvik.ranking_date}`);
    return rows;
}

/** How the line moved from its open: "Opened Duke −4.5; now −6.5 (moved 2 toward Duke)". */
export function movementText(context) {
    const market = context?.market;
    if (!market) return null;
    const { away_team: away, home_team: home } = context;
    const now = market.away_spread ?? market.spread?.[away];
    const open = market.open_spread?.[away];
    if (open == null || now == null || open === now) return null;
    const toward = now < open ? away : home;
    return `Opened ${lineText(open, away, home)}; now ${lineText(now, away, home)} (moved ${Math.abs(Math.round((now - open) * 10) / 10)} toward ${toward})`;
}

/** Where our forecast and the market disagree by enough to mention (1.5 points or more). */
export function edgeText(context) {
    const edge = context?.model_vs_market;
    if (!edge) return null;
    const { away_team: away, home_team: home } = context;
    const parts = [];
    if (edge.spread_edge != null && Math.abs(edge.spread_edge) >= 1.5) {
        // Positive: our away spread is higher (we like the away team less than the market does).
        const team = edge.spread_edge > 0 ? home : away;
        parts.push(`Courtside likes ${team} ${Math.abs(edge.spread_edge)} points more than the market`);
    }
    if (edge.total_edge != null && Math.abs(edge.total_edge) >= 3) {
        parts.push(`${parts.length ? "" : "Courtside "}expects ${Math.abs(edge.total_edge)} ${edge.total_edge > 0 ? "more" : "fewer"} points than the market’s total`);
    }
    return parts.length ? `${parts.join(" and ")}.` : "Courtside and the market agree within a point and a half.";
}

/** One line per team: "1,616 miles · 3 time zones west · +1,535 ft · 1 day of rest". */
export function travelText(team) {
    if (!team) return null;
    if (team.at_home) return [team.days_rest != null ? restText(team) : null, "at home"].filter(Boolean).join(" · ");
    const parts = [];
    if (team.miles != null) parts.push(`${team.miles.toLocaleString("en-US")} miles`);
    if (team.time_zones) parts.push(`${Math.abs(team.time_zones)} time zone${Math.abs(team.time_zones) === 1 ? "" : "s"} ${team.time_zones > 0 ? "east" : "west"}`);
    if (team.elevation_change_ft != null && Math.abs(team.elevation_change_ft) >= 1000) parts.push(`${signed(team.elevation_change_ft).replace(/\d+/, (d) => Number(d).toLocaleString("en-US"))} ft`);
    if (team.days_rest != null) parts.push(restText(team));
    return parts.join(" · ") || null;
}

function restText(team) {
    const days = team.days_rest;
    const rest = days === 1 ? "back-to-back days" : `${days} days since last game`;
    return team.games_last_7 >= 3 ? `${rest}, ${team.games_last_7} games in a week` : rest;
}

/** The site line: "Michelob ULTRA Arena · Las Vegas, NV · 2,001 ft · neutral". */
export function siteText(travel) {
    if (!travel) return null;
    return [travel.venue, [travel.city, travel.state].filter(Boolean).join(", ") || null,
        travel.elevation_ft != null && travel.elevation_ft >= 3000 ? `${travel.elevation_ft.toLocaleString("en-US")} ft` : null,
        travel.neutral_site ? "neutral site" : null,
        travel.attendance ? `${travel.attendance.toLocaleString("en-US")} attendance` : null].filter(Boolean).join(" · ");
}

/** "+2.1 fouls per 40 above an average crew" (rated crews only). */
export function crewText(officials) {
    if (!officials?.officials?.length) return null;
    const total = officials.crew_fouls_above_average;
    if (total == null) return "Not every official has enough games on file to rate this crew.";
    if (Math.abs(total) < 1) return "An average-whistle crew (within a foul of average per 40 minutes).";
    return `This crew calls ${Math.abs(total)} ${total > 0 ? "more" : "fewer"} fouls per 40 minutes than an average crew, after the teams’ own foul habits.`;
}
