/**
 * Live data straight from ESPN's public feeds, on the device, for the static site (no server): today's scores from
 * the scoreboard, and a game's live view (status, line score, team stats, box score, plays) from its summary.
 *
 * Ports utility/espn_game_center.py and the play parsing in utility/espn_game_summary.py. Courtside's away/home can
 * be ESPN's home/away at neutral sites, so ESPN's teams are matched by their ESPN IDs (published with each game as
 * ``espn_ids``); see ``espnSides``.
 */

const BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball";
export const scoreboardUrl = (day) => `${BASE}/scoreboard?dates=${day.replaceAll("-", "")}&groups=50&limit=500`;
export const summaryUrl = (eventId) => `${BASE}/summary?event=${encodeURIComponent(eventId)}`;

export const toInt = (value) => {
    const text = String(value ?? "").trim();
    return /^-?\d+$/.test(text) ? Number(text) : null;
};

/** "12:34" -> 754, "45.2" -> 45.2; null when it can't be read. */
export function clockSeconds(display) {
    const text = String(display ?? "").trim();
    const match = /^(\d{1,2}):(\d{2})(?:\.\d+)?$/.exec(text);
    if (match) return Number(match[1]) * 60 + Number(match[2]);
    const number = Number(text);
    return text !== "" && Number.isFinite(number) ? number : null;
}

/** ESPN's side ("home"/"away") as Courtside's, given the game's ``espn_flip``. */
export const ourSide = (espnSide, flip) => (espnSide !== "home" && espnSide !== "away" ? null : flip ? (espnSide === "home" ? "away" : "home") : espnSide);

/**
 * Courtside's side for each of ESPN's two teams: ``{ [espnTeamId]: "away" | "home" }``. By ESPN team ID first (the
 * game's ``espn_ids``); with only one team known, the other is the other side; with neither, ESPN's listing as
 * oriented by ``espn_flip``. ``competitors`` are ``{ id, homeAway }``.
 */
export function espnSides(competitors, game) {
    const ids = game?.espn_ids || {};
    const sides = {};
    for (const { id } of competitors) {
        if (ids.away && id === String(ids.away)) sides[id] = "away";
        else if (ids.home && id === String(ids.home)) sides[id] = "home";
    }
    const known = Object.keys(sides);
    if (competitors.length === 2 && known.length === 1) {
        const other = competitors.find(({ id }) => id !== known[0]);
        sides[other.id] = sides[known[0]] === "away" ? "home" : "away";
    } else if (!known.length) {
        for (const { id, homeAway } of competitors) {
            const side = ourSide(homeAway, game?.espn_flip === true);
            if (side) sides[id] = side;
        }
    }
    return new Set(Object.values(sides)).size === Object.keys(sides).length ? sides : {};
}

const competitorsOf = (list) => (list || []).filter((c) => c?.team?.id).map((c) => ({ id: String(c.team.id), homeAway: c.homeAway, score: toInt(c.score) }));

// ---------- Scoreboard ----------

/** ESPN's scoreboard events as ``{ [eventId]: { state, name, completed, period, clock, scheduled, competitors } }``. */
export function readScoreboard(payload) {
    const events = {};
    for (const event of payload?.events || []) {
        const competition = event?.competitions?.[0];
        if (!event?.id || !competition) continue;
        const status = competition.status || event.status || {};
        events[String(event.id)] = {
            state: status.type?.state || null, name: status.type?.name || null, completed: status.type?.completed === true,
            period: toInt(status.period), clock: status.displayClock ?? null, scheduled: competition.date || event.date || null,
            competitors: competitorsOf(competition.competitors),
        };
    }
    return events;
}

/** ``game`` with its live status and score from the scoreboard ``events`` (unchanged when ESPN doesn't list it). */
export function applyScoreboard(game, events) {
    const live = events[String(game?.broadcast_source_event_id || "")];
    if (!live || !live.state) return game;
    const sides = espnSides(live.competitors, game);
    const started = live.state !== "pre";
    const points = (side) => live.competitors.find(({ id }) => sides[id] === side)?.score ?? null;
    return {
        ...game,
        espn_status_state: live.state, espn_status_name: live.name, espn_status_period: live.period ?? game.espn_status_period,
        espn_status_display_clock: live.clock ?? game.espn_status_display_clock,
        espn_scheduled_at: live.scheduled || game.espn_scheduled_at,
        ...(started && points("away") != null && points("home") != null ? { away_points: points("away"), home_points: points("home") } : {}),
        score_status: live.state === "in" ? "in_progress" : live.completed ? "final" : game.score_status ?? null,
    };
}

/** A day (``{games, in_progress, scheduled}``) brought up to date from the scoreboard, games re-sorted into their buckets. */
export function mergeDay(day, events) {
    const all = [...(day.in_progress || []), ...(day.scheduled || []), ...(day.games || [])].map((game) => applyScoreboard(game, events));
    return {
        ...day,
        in_progress: all.filter((game) => game.espn_status_state === "in" || game.score_status === "in_progress"),
        games: all.filter((game) => game.espn_status_state !== "in" && game.score_status !== "in_progress"
            && (game.score_status === "final" || game.espn_status_state === "post" && game.away_points != null)),
        scheduled: all.filter((game) => game.espn_status_state !== "in" && game.score_status !== "in_progress"
            && !(game.score_status === "final" || game.espn_status_state === "post" && game.away_points != null)),
    };
}

// ---------- A game's summary ----------

const TEAM_STATS = [
    ["fieldGoalsMade-fieldGoalsAttempted", "fg"], ["fieldGoalPct", "fg_pct"],
    ["threePointFieldGoalsMade-threePointFieldGoalsAttempted", "three"], ["threePointFieldGoalPct", "three_pct"],
    ["freeThrowsMade-freeThrowsAttempted", "ft"], ["freeThrowPct", "ft_pct"],
    ["totalRebounds", "reb"], ["offensiveRebounds", "oreb"], ["defensiveRebounds", "dreb"], ["assists", "ast"],
    ["steals", "stl"], ["blocks", "blk"], ["totalTurnovers", "to"], ["fouls", "pf"], ["pointsInPaint", "paint"],
    ["fastBreakPoints", "fast_break"], ["turnoverPoints", "off_turnovers"], ["largestLead", "largest_lead"],
];
const PLAYER_STATS = {
    minutes: "min", points: "pts", "fieldGoalsMade-fieldGoalsAttempted": "fg",
    "threePointFieldGoalsMade-threePointFieldGoalsAttempted": "three", "freeThrowsMade-freeThrowsAttempted": "ft",
    rebounds: "reb", assists: "ast", turnovers: "to", steals: "stl", blocks: "blk",
    offensiveRebounds: "oreb", defensiveRebounds: "dreb", fouls: "pf",
};

const competitionOf = (payload) => payload?.header?.competitions?.[0] || {};

/** The feed's plays in its own order (ESPN's sequence numbers aren't monotonic), scores as ESPN lists them. */
export function readPlays(payload) {
    if (!Array.isArray(payload?.plays)) return [];
    const plays = [];
    payload.plays.forEach((play, index) => {
        if (!play || typeof play !== "object") return;
        const period = play.period && typeof play.period === "object" ? toInt(play.period.number) : null;
        const away = toInt(play.awayScore), home = toInt(play.homeScore);
        if (period == null || away == null || home == null) return;
        plays.push({
            id: String(play.id || `index-${index}`), period, clock: String(play.clock?.displayValue || ""),
            seconds: clockSeconds(play.clock?.displayValue), away, home, team: String(play.team?.id || ""),
            type: String(play.type?.text || ""), text: String(play.text || "").slice(0, 140),
            made: play.scoringPlay === true, value: toInt(play.scoreValue) || 0,
        });
    });
    return plays;
}

/** The run still going at the end of ``plays`` (chronological, Courtside's scores): ``{side, points, against}``. */
export function scoringRun(plays) {
    let side = null, points = 0, against = 0, previous = null;
    for (const play of plays) {
        if (previous == null) { previous = play; continue; }
        const delta = { away: play.away - previous.away, home: play.home - previous.home };
        previous = play;
        if (delta.away < 0 || delta.home < 0 || (!delta.away && !delta.home)) continue;
        const scorer = delta.away > delta.home ? "away" : "home";
        const other = scorer === "away" ? "home" : "away";
        if (scorer === side && !delta[other]) points += delta[scorer];
        else { side = scorer; points = delta[scorer]; against = delta[other]; }
    }
    return side ? { side, points, against } : null;
}

/**
 * A game's live view (what the API's ``/games/:id/live`` answers as ``center``) from ESPN's summary ``payload``.
 * ``game`` supplies Courtside's team names and ``espn_ids``.
 */
export function gameCenter(payload, game, eventId) {
    const competition = competitionOf(payload);
    const kind = competition.status?.type || {};
    const status = {
        state: kind.state || null, name: kind.name || null, completed: kind.completed === true,
        detail: kind.shortDetail || kind.detail || null, period: toInt(competition.status?.period), clock: competition.status?.displayClock ?? null,
    };
    const live = status.state === "in";
    const sideOf = espnSides(competitorsOf(competition.competitors), game);
    const espnAwayIsOurs = sideOf[competitorsOf(competition.competitors).find((c) => c.homeAway === "away")?.id] !== "home";
    const teams = {};
    for (const competitor of competition.competitors || []) {
        const team = competitor?.team || {};
        const side = sideOf[String(team.id)];
        if (!side || !team.id) continue;
        const logos = team.logos || [];
        teams[side] = {
            name: side === "away" ? game.away_team : game.home_team, espn_id: String(team.id),
            abbreviation: team.abbreviation ?? null, color: team.color ?? null, alternate_color: team.alternateColor ?? null,
            logo: team.logo || (logos[0] && typeof logos[0] === "object" ? logos[0].href : null) || null,
            score: toInt(competitor.score),
            record: (competitor.record || []).find((row) => row && row.summary)?.summary ?? null,
            linescores: (competitor.linescores || []).map((line) => toInt(line?.displayValue)),
            stats: {}, players: [],
        };
    }
    for (const group of payload?.boxscore?.teams || []) {
        const side = sideOf[String(group?.team?.id)];
        if (!teams[side]) continue;
        teams[side].color = teams[side].color || group.team.color || null;
        teams[side].logo = teams[side].logo || group.team.logo || null;
        const values = Object.fromEntries((group.statistics || []).filter((stat) => stat && typeof stat === "object").map((stat) => [stat.name, stat.displayValue]));
        teams[side].stats = Object.fromEntries(TEAM_STATS.filter(([theirs]) => values[theirs] != null && values[theirs] !== "").map(([theirs, ours]) => [ours, values[theirs]]));
    }
    for (const group of payload?.boxscore?.players || []) {
        const side = sideOf[String(group?.team?.id)];
        const stats = group?.statistics?.[0];
        if (!teams[side] || !Array.isArray(stats?.keys)) continue;
        teams[side].players = (stats.athletes || []).flatMap((athlete) => {
            const person = athlete?.athlete || {};
            if (!person.displayName) return [];
            const values = athlete.stats || [];
            const line = values.length === stats.keys.length
                ? Object.fromEntries(stats.keys.map((key, i) => [PLAYER_STATS[key], values[i]]).filter(([key]) => key)) : {};
            return [{
                id: String(person.id || ""), name: person.displayName, short: person.shortName ?? null, jersey: person.jersey ?? null,
                position: person.position?.abbreviation ?? null, headshot: person.headshot?.href ?? null, starter: athlete.starter === true,
                played: Object.keys(line).length > 0 && athlete.didNotPlay !== true, ejected: athlete.ejected === true, ...line,
            }];
        });
    }
    const plays = readPlays(payload).map((play) => ({
        id: play.id, period: play.period, clock: play.clock, text: play.text, type: play.type,
        side: sideOf[play.team] ?? null, scoring: play.made && play.value > 0, value: play.value,
        away: espnAwayIsOurs ? play.away : play.home, home: espnAwayIsOurs ? play.home : play.away,
    }));
    const run = scoringRun(plays);
    return {
        status, live, espn_event_id: String(eventId),
        espn_url: `https://www.espn.com/mens-college-basketball/game/_/gameId/${eventId}`,
        teams, plays: [...plays].reverse(), run: run && run.points >= 6 ? run : null,
        has_box: Object.values(teams).some((team) => team.players.length > 0),
    };
}
