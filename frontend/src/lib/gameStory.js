/*
 * The story of one game, from one team's side: what decided it, in points.
 *
 * The margin ledger splits the final margin exactly into shot-making (points per
 * scoring chance) and volume (how many chances each side got), and splits
 * volume into the turnover battle, the offensive glass and the rest (pace,
 * fouls). A scoring chance is a field-goal attempt or a 0.44-weighted free-throw
 * attempt, so points = chances × points per chance holds for both teams and
 * the parts always add up to the margin.
 *
 * Keys are the storylines worth reading first, each worth a number of points
 * for or against the chapter's team, ranked by size. The sheet uses them for
 * its headline, its highlight cards and the order of its sections, so a game
 * decided at the line reads differently from one decided by a second-half run.
 */

const n = (value) => (value == null || Number.isNaN(Number(value)) ? null : Number(value));
const r1 = (value) => (value == null ? null : Math.round(value * 10) / 10);
const signed = (value, digits = 0) => (value == null ? "—" : `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(digits)}`);
const SUFFIX = /^(jr\.?|sr\.?|ii|iii|iv|v)$/i;
const lastName = (name) => String(name).split(/\s+/).filter((part) => part && !SUFFIX.test(part)).at(-1) || name;
const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

export function metric(store, group, team) {
    return (store.metrics || []).find((m) => m.group === group && (!team || m.team === team));
}

function metricsOf(store, group, team) {
    return (store.metrics || []).filter((m) => m.group === group && (!team || m.team === team));
}

/** Exact split of the margin: shot-making + turnovers + glass + other = final margin. */
export function marginLedger(a, b) {
    const chances = (x) => (n(x.fga) ?? 0) + 0.44 * (n(x.fta) ?? 0);
    const ca = chances(a), cb = chances(b);
    if (!ca || !cb || a.points == null || b.points == null) return null;
    const ea = a.points / ca, eb = b.points / cb;
    const value = (ea + eb) / 2;
    const making = (ea - eb) * (ca + cb) / 2;
    const volume = (ca - cb) * value;
    const turnovers = ((n(b.tov_count) ?? 0) - (n(a.tov_count) ?? 0)) * value;
    const glass = ((n(a.orb_count) ?? 0) - (n(b.orb_count) ?? 0)) * value;
    return {
        margin: a.points - b.points,
        chances: { us: r1(ca), them: r1(cb) }, perChance: { us: Math.round(ea * 100) / 100, them: Math.round(eb * 100) / 100 },
        parts: [
            { key: "making", label: "Shot-making", points: r1(making), detail: `${ea.toFixed(2)} vs ${eb.toFixed(2)} points per scoring chance` },
            { key: "turnovers", label: "Turnover battle", points: r1(turnovers), detail: `${n(a.tov_count) ?? "—"} vs ${n(b.tov_count) ?? "—"} turnovers` },
            { key: "glass", label: "Offensive glass", points: r1(glass), detail: `${n(a.orb_count) ?? "—"} vs ${n(b.orb_count) ?? "—"} offensive rebounds` },
            { key: "other", label: "Pace, fouls, the rest", points: r1(volume - turnovers - glass), detail: `${r1(ca)} vs ${r1(cb)} scoring chances` },
        ],
    };
}

function gameTypes({ store, margin, lateEntering, opponentRank, expected }) {
    const out = [];
    const overtime = metric(store, "shape.result")?.value?.overtimes;
    const path = metric(store, "shape.winner_path")?.value || {};
    const abs = Math.abs(margin);
    if (overtime) out.push(overtime > 1 ? `${overtime} overtimes` : "Overtime");
    else if (abs <= 3) out.push("Nailbiter");
    else if (abs <= 6) out.push("Close game");
    else if (abs >= 20) out.push(margin > 0 ? "Rout" : "Blown out");
    if ((path.largest_deficit || 0) >= 10) out.push(margin > 0 ? `Came back from ${path.largest_deficit} down` : `Blew a ${path.largest_deficit}-point lead`);
    else if (path.wire_to_wire && margin > 0) out.push("Wire to wire");
    if (lateEntering != null && Math.abs(lateEntering) <= 4 && abs >= 10) out.push(margin > 0 ? "Pulled away late" : "Faded late");
    if (expected != null && Math.sign(expected) !== Math.sign(margin) && Math.abs(expected) >= 4) out.push(margin > 0 ? "Upset win" : "Upset loss");
    else if (opponentRank && opponentRank <= 50 && margin > 0) out.push(`Top-${opponentRank <= 25 ? 25 : 50} win`);
    return out.slice(0, 3);
}

/** Everything the game sheet needs to tell the story from ``us``'s side. */
export function gameStory(store, us) {
    const them = store.teams.away === us ? store.teams.home : store.teams.away;
    const t = store.tables?.teams || {}, a = t[us] || {}, b = t[them] || {};
    const final = store.final || {};
    const margin = (n(final[us]) ?? a.points ?? 0) - (n(final[them]) ?? b.points ?? 0);
    const won = margin > 0;
    const ledger = marginLedger(a, b);
    const val = (group, team, key) => n(metric(store, group, team)?.value?.[key]);
    const late = metric(store, "late.entering")?.value?.final_5;
    const lateEntering = late?.entering ? late.entering[us] - late.entering[them] : null;
    const lateScored = late?.scored ? late.scored[us] - late.scored[them] : null;
    const resume = metric(store, "resume.opponent", us)?.value || {};
    const espn = metric(store, "forecast.espn")?.value;
    const expected = espn?.favorite && espn.spread != null ? (espn.favorite === us ? espn.spread : espn.favorite === them ? -espn.spread : null) : null;
    const keys = [];
    const add = (key) => { if (key && key.points != null && Number.isFinite(key.points)) keys.push(key); };

    // From the ledger: the three repeatable battles.
    if (ledger) {
        const part = (key) => ledger.parts.find((p) => p.key === key);
        const making = part("making"), turnovers = part("turnovers"), glass = part("glass");
        add({ key: "making", module: "shots", rows: ["eFG%"], points: making.points, family: "shooting", title: making.points >= 0 ? `Out-shot ${them}` : `Out-shot by ${them}`,
            phrase: making.points >= 0 ? `better shot-making (${signed(making.points)})` : `colder shooting (${signed(making.points)})`,
            detail: `eFG% ${r1(a.efg) ?? "—"} vs ${r1(b.efg) ?? "—"} · 3PT ${a.fg3m ?? "—"}-${a.fg3a ?? "—"} vs ${b.fg3m ?? "—"}-${b.fg3a ?? "—"}` });
        const live = val("poss.turnovers", us, "live"), offUs = val("poss.turnovers", us, "points_off"), offThem = val("poss.turnovers", them, "points_off");
        add({ key: "turnovers", module: "factors", rows: ["Turnovers ↓", "Points off turnovers"], points: turnovers.points,
            title: turnovers.points >= 0 ? "Won the turnover battle" : "Lost the turnover battle",
            phrase: turnovers.points >= 0 ? `a turnover edge worth ${signed(turnovers.points)}` : `${plural(a.tov_count ?? 0, "turnover")} that cost ${Math.abs(turnovers.points).toFixed(0)}`,
            detail: `${a.tov_count ?? "—"} vs ${b.tov_count ?? "—"} turnovers${live != null ? ` (${live} live-ball)` : ""} · points off them ${offThem ?? "—"}-${offUs ?? "—"}` });
        const second = [val("shots.putbacks", us, "second_chance_points"), val("shots.putbacks", them, "second_chance_points")];
        add({ key: "glass", module: "factors", rows: ["OREB%", "Second-chance pts"], points: glass.points,
            title: glass.points >= 0 ? "Owned the offensive glass" : "Beaten on the glass",
            phrase: glass.points >= 0 ? `the offensive glass (${signed(glass.points)})` : `the glass (${signed(glass.points)})`,
            detail: `${a.orb_count ?? "—"} vs ${b.orb_count ?? "—"} offensive rebounds · second-chance points ${second[0] ?? "—"}-${second[1] ?? "—"}` });
    }

    // Shooting against each team's own season: the variance that decides single games.
    const luck = (team, kind) => metricsOf(store, "shots.luck", team).find((m) => m.id?.endsWith(`-${kind}`))?.value;
    const above = (team, kind, worth) => { const v = luck(team, kind); return v && v.diff != null && v.attempts ? (v.diff / 100) * v.attempts * worth : null; };
    const threeNet = (above(us, "three", 3) ?? 0) - (above(them, "three", 3) ?? 0);
    if (luck(us, "three") || luck(them, "three")) {
        const mine = luck(us, "three"), theirs = luck(them, "three");
        // Credit the side that moved most: our hot hand, or their cold one.
        const oursAbove = above(us, "three", 3) ?? 0, theirsAbove = above(them, "three", 3) ?? 0;
        const phrase = threeNet >= 0
            ? (oursAbove >= -theirsAbove ? `hot three-point shooting (${signed(oursAbove)} vs season)` : `${them} going cold from three (${signed(theirsAbove)} vs its season)`)
            : (-oursAbove >= theirsAbove ? `cold three-point shooting (${signed(oursAbove)} vs season)` : `${them} getting hot from three (${signed(theirsAbove)} vs its season)`);
        add({ key: "variance", family: "shooting", module: "shots", rows: ["3PT"], points: r1(threeNet), weight: 0.9,
            title: threeNet >= 0 ? "Three-point variance helped" : "Three-point variance hurt", phrase,
            detail: [mine && `${us} ${mine.made}-${mine.attempts} (${r1(mine.game)}% vs ${r1(mine.season)}% season)`, theirs && `${them} ${theirs.made}-${theirs.attempts} (${r1(theirs.game)}% vs ${r1(theirs.season)}%)`].filter(Boolean).join(" · ") });
    }
    const ftDiff = (n(a.ftm) ?? 0) - (n(b.ftm) ?? 0);
    add({ key: "line", module: "factors", rows: ["FT"], points: ftDiff, weight: 0.7, title: ftDiff >= 0 ? "Won at the line" : "Lost at the line",
        phrase: ftDiff >= 0 ? `${ftDiff} more points at the line` : `${-ftDiff} fewer points at the line`,
        detail: `FT ${a.ftm ?? "—"}-${a.fta ?? "—"} vs ${b.ftm ?? "—"}-${b.fta ?? "—"} · FT rate ${r1(a.ftr) ?? "—"} vs ${r1(b.ftr) ?? "—"}` });
    const pair = (group, key) => [val(group, us, key), val(group, them, key)];
    const [tu, tt] = pair("shots.transition", "points");
    if (tu != null && tt != null) add({ key: "transition", module: "factors", rows: ["Transition pts"], points: tu - tt, weight: 0.7,
        title: tu >= tt ? "Won in transition" : "Beaten in transition", phrase: tu >= tt ? `a ${signed(tu - tt)} transition edge` : `a ${signed(tu - tt)} transition deficit`, detail: `Transition points ${tu}-${tt}` });
    const [pu, pt] = pair("shots.three_rate", "paint_points");
    if (pu != null && pt != null) add({ key: "paint", module: "shots", rows: ["Paint points"], points: pu - pt, weight: 0.4,
        title: pu >= pt ? "Controlled the paint" : "Lost the paint", phrase: pu >= pt ? `a ${signed(pu - pt)} edge in the paint` : `a ${signed(pu - pt)} deficit in the paint`, detail: `Paint points ${pu}-${pt}` });
    const [bu, bt] = [val("balance.bench", us, "points"), val("balance.bench", them, "points")];
    if (bu != null && bt != null) add({ key: "bench", module: "rotation", points: bu - bt, weight: 0.2, title: bu >= bt ? "Bench edge" : "Out-benched",
        phrase: bu >= bt ? `a ${signed(bu - bt)} bench edge` : `a ${signed(bu - bt)} bench deficit`, detail: `Bench points ${bu}-${bt}` });

    // Moments: the late game when it was close, the run that broke it open.
    if (lateEntering != null && Math.abs(lateEntering) <= 6 && lateScored != null) {
        const wp = metric(store, "late.wp_at_5")?.value?.[us];
        add({ key: "late", module: "late", points: lateScored, weight: 1.6, title: lateScored >= 0 ? "Won the final five minutes" : "Lost the final five minutes",
            phrase: lateScored >= 0 ? `a ${late.scored[us]}-${late.scored[them]} finish` : `a ${late.scored[us]}-${late.scored[them]} finish`,
            detail: `Entered the last 5:00 ${lateEntering > 0 ? `up ${lateEntering}` : lateEntering < 0 ? `down ${-lateEntering}` : "tied"}${wp != null ? ` (${Math.round(wp)}% to win)` : ""} · outscored ${late.scored[us]}-${late.scored[them]}` });
    }
    const runs = (store.tables?.timeline?.events || []).filter((e) => e.kind === "run").sort((x, y) => y.points - x.points);
    const run = runs[0];
    if (run && run.points >= 10) {
        const mine = run.team === us;
        const at = metricsOf(store, "runs.runs").find((m) => m.value?.points === run.points && m.team === run.team)?.value;
        add({ key: "run", module: "runs", points: (mine ? 1 : -1) * run.points, weight: 0.55, title: mine ? `${run.points}-point run` : `Gave up a ${run.points}-point run`,
            phrase: mine ? `a ${run.label} run` : `a ${run.label} run against`,
            detail: at ? `${at.start}–${at.end} · ${Object.entries(at.scorers || {}).sort((x, y) => y[1] - x[1]).slice(0, 3).map(([name, pts]) => `${lastName(name)} ${pts}`).join(", ")}` : run.label });
    }
    // People: the biggest swing against a player's own season, either side.
    const swings = metricsOf(store, "players.swings").filter((m) => Math.abs(m.value?.diff || 0) >= 6).sort((x, y) => Math.abs(y.value.diff) - Math.abs(x.value.diff));
    swings.slice(0, 2).forEach((m) => {
        const mine = m.team === us, up = m.value.diff > 0;
        const line = (store.tables?.players?.[m.team] || []).find((p) => p.player === m.player);
        add({ key: `swing-${m.player}`, module: "rotation", player: m.player, points: (mine === up ? 1 : -1) * Math.abs(m.value.diff), weight: 0.6,
            title: `${m.player}${mine ? "" : ` (${m.team})`} ${up ? "above" : "below"} form`,
            phrase: `${m.player}${mine ? "" : ` of ${m.team}`} playing ${up ? "well above" : "well below"} season form`,
            detail: `Game Score ${r1(m.value.game_score)} vs ${r1(m.value.season)} season${line ? ` · ${line.points ?? 0} pts, ${line.rebounds ?? 0} reb, ${line.assists ?? 0} ast` : ""}` });
    });
    metricsOf(store, "timing.foul_sit").filter((m) => Math.abs(m.value?.net || 0) >= 7).slice(0, 1).forEach((m) => {
        const mine = m.team === us;
        const net = (mine ? 1 : -1) * m.value.net;
        add({ key: "fouls", module: "rotation", points: net, weight: 0.5, title: `${m.player} in foul trouble`,
            phrase: `${m.player}'s foul trouble`, detail: m.text || `${m.team} ${signed(m.value.net)} while ${m.player} sat` });
    });

    const ranked = keys.map((key) => ({ ...key, size: Math.abs(key.points) * (key.weight ?? 1) }))
        .filter((key) => key.size >= 1.5).sort((x, y) => y.size - x.size);
    const top = ranked.slice(0, 4);
    // Headline reasons come from different families, so it never says "shot well" twice.
    const distinct = (list) => list.filter((key, at) => !key.family || list.findIndex((other) => other.family === key.family) === at);
    const helped = distinct(ranked.filter((key) => key.points > 0)), hurt = distinct(ranked.filter((key) => key.points < 0));
    const abs = Math.abs(margin);
    let headline;
    if (won) headline = `${us} won by ${abs} on ${[helped[0], helped[1]].filter(Boolean).map((k) => k.phrase).join(" and ") || "a little of everything"}`
        + (hurt[0] ? `, overcoming ${hurt[0].phrase}.` : ".");
    else headline = `${us} lost by ${abs}: ${[hurt[0], hurt[1]].filter(Boolean).map((k) => k.phrase).join(" and ") || "small margins everywhere"}`
        + (helped[0] ? `, despite ${helped[0].phrase}.` : ".");
    if (!margin) headline = `${us} and ${them} finished level.`;

    // Section order: the module behind the biggest keys first. The late game only leads when it was close.
    const weight = {};
    ranked.forEach((key, at) => { weight[key.module] = (weight[key.module] || 0) + key.size / (at + 1); });
    const close = lateEntering != null && Math.abs(lateEntering) <= 8;
    const modules = ["factors", "shots", close ? "late" : "runs"].sort((x, y) => (weight[y] || 0) - (weight[x] || 0));
    const highlight = new Set(top.slice(0, 3).flatMap((key) => key.rows || []));

    // Against its own season (z-scores), and the context a March reader wants.
    const pattern = (metric(store, "march.pattern", us)?.value || []).filter((row) => Math.abs(row.z || 0) >= 1).slice(0, 3);
    const rest = metric(store, "resume.rest", us)?.value;
    const form = metric(store, "resume.form", us)?.value;
    const ours = metric(store, "forecast.ours")?.value;
    const context = [
        resume.opponent_rank ? `vs KenPom #${resume.opponent_rank} (${resume.tier})` : null,
        expected != null ? `${expected > 0 ? `favored by ${expected}` : expected < 0 ? `${-expected}-point underdog` : "pick'em"} · ${margin - expected >= 0 ? "beat" : "missed"} the line by ${Math.abs(margin - expected).toFixed(1)}` : null,
        ours?.winner_probability != null && ours.teams?.[us] ? `our forecast ${Math.round(ours.teams[us].median)}-${Math.round(ours.teams[them]?.median ?? 0)}` : null,
        rest?.back_to_back ? "back-to-back" : rest?.three_in_five ? "third game in five days" : null,
        form?.streak ? `came in ${form.record?.[0]}-${form.record?.[1]}, ${form.streak}` : null,
    ].filter(Boolean);
    return { us, them, margin, won, ledger, keys: top, allKeys: ranked, headline, types: gameTypes({ store, margin, lateEntering, opponentRank: resume.opponent_rank, expected }),
        modules, close, highlight, pattern, context, lateEntering, lateScored, expected };
}
