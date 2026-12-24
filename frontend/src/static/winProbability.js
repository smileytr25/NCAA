/**
 * Win probability through a game, on the device (for the static site): a port of modeling/win_probability.py and
 * the series assembly in utility/game_win_probability.py. See the Python module for the model and how its constants
 * were chosen; the two must stay in step.
 */
import { espnSides, readPlays } from "./espn.js";

const HALF = 1200, OVERTIME = 300;
const SCORING_LUMP = 1.75;
const LAST_POSSESSION_VARIANCE = 3.0;
const PRIOR_WEIGHT = 32.0;
const Z90 = 2.5631031311;  // q90 - q10 in standard deviations

/**
 * The standard normal CDF, through Numerical Recipes' erfc approximation (relative error under 1.2e-7: far below
 * the four decimals the series keeps).
 */
export function normalCdf(x) {
    const z = Math.abs(x) / Math.SQRT2;
    const t = 1 / (1 + 0.5 * z);
    const tau = t * Math.exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806
        + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
    return x >= 0 ? 1 - tau / 2 : tau / 2;
}

export function elapsedSeconds(period, clockLeft) {
    if (period <= 2) return (period - 1) * HALF + (HALF - clockLeft);
    return 2 * HALF + (period - 3) * OVERTIME + (OVERTIME - clockLeft);
}

const periodEnd = (period) => (period <= 2 ? 2 * HALF : 2 * HALF + (period - 2) * OVERTIME);

/** One row per score change in feed order; ``awaySide`` is true when ESPN's away is Courtside's away. */
export function scoreChanges(plays, awaySide) {
    const rows = [];
    let last = [0, 0];
    for (const play of plays) {
        if (play.seconds == null || play.period < 1) continue;
        const [away, home] = awaySide ? [play.away, play.home] : [play.home, play.away];
        if (away === last[0] && home === last[1]) {
            if (rows.length && play.made && !rows[rows.length - 1].scoring) Object.assign(rows[rows.length - 1], { text: play.text || "", scoring: true });
            continue;
        }
        const clock = Math.min(play.seconds, play.period <= 2 ? HALF : OVERTIME);
        let elapsed = elapsedSeconds(play.period, clock);
        if (rows.length && elapsed < rows[rows.length - 1].elapsed) elapsed = rows[rows.length - 1].elapsed;
        rows.push({ elapsed, period: play.period, away, home, text: play.text || "", scoring: Boolean(play.made) });
        last = [away, home];
    }
    return rows;
}

function remaining(prior, score, played, left) {
    const mu = Number(prior.median_pts);
    const sigma = (Number(prior.q90) - Number(prior.q10)) / Z90;
    if (!Number.isFinite(mu) || mu <= 0 || !Number.isFinite(sigma)) throw new Error("Invalid pregame distribution");
    const rateVariance = Math.max(sigma ** 2 - mu, mu * 0.01) / PRIOR_WEIGHT;
    const alpha = mu ** 2 / rateVariance + score, beta = mu / rateVariance + played;
    const mean = left * alpha / beta;
    return [mean, SCORING_LUMP * mean + left ** 2 * alpha / beta ** 2];
}

/** The away team's chance to win from this score, ``elapsed`` seconds in, during ``period``. */
export function awayWinProbability(priorAway, priorHome, away, home, elapsed, period) {
    const end = periodEnd(period);
    if (elapsed >= end && away !== home) return away > home ? 1 : 0;
    const played = elapsed / (2 * HALF), left = Math.max(0, end - elapsed) / (2 * HALF);
    const [aMean, aVar] = remaining(priorAway, away, played, left);
    const [hMean, hVar] = remaining(priorHome, home, played, left);
    const margin = away - home + aMean - hMean;
    let variance = aVar + hVar;
    if (left > 0) variance = Math.max(variance, LAST_POSSESSION_VARIANCE);
    if (variance <= 0) return margin === 0 ? 0.5 : Number(margin > 0);
    return normalCdf(margin / Math.sqrt(variance));
}

const round4 = (value) => Math.round(value * 10000) / 10000;

/** The series the API's ``/games/:id/win-probability`` answers, or null when there's nothing to plot. */
export function winProbabilitySeries(prediction, awayTeam, homeTeam, changes, { final = false, swings = 3 } = {}) {
    const priorAway = prediction?.[awayTeam], priorHome = prediction?.[homeTeam];
    if (!priorAway || !priorHome) return null;
    const points = [{ t: 0, p: round4(awayWinProbability(priorAway, priorHome, 0, 0, 0, 1)), a: 0, h: 0, text: "Tipoff" }];
    for (const row of changes) {
        points.push({ t: row.elapsed, p: round4(awayWinProbability(priorAway, priorHome, row.away, row.home, row.elapsed, row.period)), a: row.away, h: row.home, text: row.text.slice(0, 120) });
    }
    if (final && changes.length) {
        const last = changes[changes.length - 1];
        if (last.away !== last.home) points.push({ t: periodEnd(last.period), p: last.away > last.home ? 1 : 0, a: last.away, h: last.home, text: "Final" });
    }
    if (points.length < 2) return null;
    const moves = points.slice(1).map((point, i) => [Math.abs(point.p - points[i].p), i + 1]).filter(([, i]) => points[i].text !== "Final")
        .sort((a, b) => b[0] - a[0] || b[1] - a[1]);
    const periods = Math.max(2, changes.length ? changes[changes.length - 1].period : 2);
    return { away: awayTeam, home: homeTeam, points, game_seconds: periodEnd(periods), periods, pregame: points[0].p,
        swings: moves.slice(0, swings).map(([, i]) => i), method: "gamma_normal_score_changes" };
}

/**
 * The series for a game from ESPN's summary ``payload`` and its pregame ``prediction`` (team -> distribution), with
 * the live "Now" point between baskets. ``game`` supplies the names and ``espn_ids``.
 */
export function seriesFromSummary(payload, game, prediction) {
    const plays = readPlays(payload);
    if (!plays.length) return null;
    const kind = payload?.header?.competitions?.[0]?.status?.type || {};
    const live = kind.state === "in";
    const competitors = (payload?.header?.competitions?.[0]?.competitors || []).filter((c) => c?.team?.id).map((c) => ({ id: String(c.team.id), homeAway: c.homeAway }));
    const sides = espnSides(competitors, game);
    const espnAway = competitors.find((c) => c.homeAway === "away");
    const changes = scoreChanges(plays, !espnAway || sides[espnAway.id] !== "home");
    const final = kind.completed === true;
    const series = winProbabilitySeries(prediction, game.away_team, game.home_team, changes, { final });
    if (!series) return null;
    if (live) {
        const latest = [...plays].reverse().find((play) => play.seconds != null && play.period >= 1);
        const end = series.points[series.points.length - 1];
        if (latest) {
            const now = elapsedSeconds(latest.period, latest.seconds);
            if (now > end.t) {
                const p = awayWinProbability(prediction[game.away_team], prediction[game.home_team], end.a, end.h, now, latest.period);
                series.points.push({ t: now, p: round4(p), a: end.a, h: end.h, text: "Now" });
                series.now = now;
            }
        }
    }
    return { ...series, final, live };
}
