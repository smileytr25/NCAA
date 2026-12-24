import { formatDate } from "../../lib/api";

/*
 * A team's season profile: the first page of its chapter in the exported book
 * and the top of its chapter on screen. Read top to bottom it answers the March
 * questions in order: who is this team, how good is each part of it against
 * Division I, does it pass the tournament tests, what wins it games, what has
 * it proven, and who carries it. Data: /api/booklet/team (profile + kenpom).
 */

const POS = "var(--color-positive)";
const NEG = "var(--color-negative)";
const WATCH = "var(--color-caution)";
const INK = "var(--color-slate-100)";
const MUTED = "var(--color-slate-500)";
const GRID = "var(--color-line)";
const ACCENT = "var(--viz-away)";

const one = (v) => (v == null ? "—" : Number(v).toFixed(1));
const signed = (v, digits = 1) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}`);
const rec = (pair) => (pair ? `${pair[0]}-${pair[1]}` : "—");
const ordinal = (n) => { const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th"); return `${n}${s}`; };
const VENUE = { home: "vs", away: "at", neutral: "vs" };

const SUFFIX = /^(jr\.?|sr\.?|ii|iii|iv|v)$/i;
const last = (name) => String(name).split(/\s+/).filter((part) => part && !SUFFIX.test(part)).at(-1) || name;

function Section({ title, note, children, className = "" }) {
    return <section className={className}>
        <h3 className="mb-1 flex items-baseline justify-between gap-2 border-b border-line pb-0.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-slate-300">
            <span>{title}</span>{note && <span className="text-[9px] font-normal normal-case tracking-normal text-slate-500">{note}</span>}
        </h3>
        {children}
    </section>;
}

function Tile({ label, value, sub }) {
    return <div className="rounded-md px-2 py-1 ring-1 ring-line">
        <p className="text-[8.5px] uppercase tracking-[0.05em] text-slate-500">{label}</p>
        <p className="text-[15px] font-semibold leading-5 tabular-nums text-slate-100">{value}</p>
        {sub && <p className="text-[8.5px] leading-3 text-slate-500">{sub}</p>}
    </div>;
}

/* ------------------------------------------------------------------ percentiles */

const GROUPS = [
    ["Offense", ["ortg", "efg", "tov", "orb", "ftr", "three_pct", "ft_pct"]],
    ["Defense", ["drtg", "opp_efg", "forced_tov", "dreb", "opp_ftr", "opp_three_pct"]],
    ["Style and margins", ["pace", "three_rate", "rim_share", "transition_diff", "second_chance_diff", "late_net"]],
];

function tone(m) {
    if (m.pct == null || m.direction === 0) return ACCENT;
    return m.pct >= 67 ? POS : m.pct <= 33 ? NEG : MUTED;
}

function valueText(key, value) {
    if (value == null) return "—";
    if (key.endsWith("_diff") || key === "late_net") return signed(value);
    return one(value);
}

function Percentiles({ measures }) {
    return <table className="w-full text-[9.5px] leading-[13px]">
        <tbody>{GROUPS.map(([group, keys]) => [
            <tr key={group}><td colSpan={4} className="pt-1 text-[8.5px] font-semibold uppercase tracking-[0.06em] text-slate-500">{group}</td></tr>,
            ...keys.filter((key) => measures[key]).map((key) => {
                const m = measures[key];
                return <tr key={key} className="border-t border-line">
                    <td className="whitespace-nowrap py-[1px] pr-1 text-slate-300">{m.label}{m.direction < 0 ? " ↓" : ""}</td>
                    <td className="w-[38px] text-right tabular-nums text-slate-100">{valueText(key, m.value)}</td>
                    <td className="w-[112px] px-1.5">
                        <div className="relative h-[8px]">
                            <span className="absolute inset-x-0 top-[3.5px] h-px" style={{ background: GRID }} />
                            <span className="absolute top-0 h-full w-px" style={{ left: "50%", background: "var(--color-line-strong)" }} />
                            {m.pct != null && <span className="absolute top-[0.5px] h-[7px] w-[7px] -translate-x-1/2 rounded-full" style={{ left: `${m.pct}%`, background: tone(m) }} />}
                        </div>
                    </td>
                    <td className="w-[44px] whitespace-nowrap text-right tabular-nums text-slate-500">{m.rank ? `#${m.rank}` : "—"}</td>
                </tr>;
            }),
        ])}</tbody>
    </table>;
}

/* ------------------------------------------------------------------ checklist */

const STATUS = {
    strength: { label: "Strength", color: POS, mark: "✓" },
    watch: { label: "Watch", color: WATCH, mark: "!" },
    concern: { label: "Concern", color: NEG, mark: "✕" },
    unknown: { label: "Untested", color: MUTED, mark: "?" },
};

function Checklist({ items }) {
    const counts = items.reduce((all, item) => ({ ...all, [item.status]: (all[item.status] || 0) + 1 }), {});
    return <div>
        <p className="mb-1 text-[9px] text-slate-500">{["strength", "watch", "concern"].map((key) => `${counts[key] || 0} ${STATUS[key].label.toLowerCase()}${key === "strength" && counts[key] !== 1 ? "s" : ""}`).join(" · ")}</p>
        <ul className="space-y-[3px]">{items.map((item) => {
            const s = STATUS[item.status] || STATUS.unknown;
            return <li key={item.key} className="grid grid-cols-[13px_minmax(0,1fr)] gap-1.5 text-[9.5px] leading-[12px]">
                <span className="mt-[1px] flex h-[12px] w-[12px] items-center justify-center rounded-full text-[8px] font-bold" style={{ background: `color-mix(in srgb, ${s.color} 22%, transparent)`, color: s.color }} aria-label={s.label}>{s.mark}</span>
                <span><span className="font-semibold text-slate-100">{item.label}</span> <span className="tabular-nums text-slate-300">{item.value}</span>
                    {item.note && <span className="block text-[8.5px] text-slate-500">{item.note}</span>}</span>
            </li>;
        })}</ul>
    </div>;
}

/* ------------------------------------------------------------------ season arc */

function SeasonArc({ log }) {
    if (!log?.length) return null;
    const W = 720, H = 104, top = 14, bottom = 26, mid = top + (H - top - bottom) / 2;
    const peak = Math.max(10, ...log.map((g) => Math.abs(g.margin)));
    const step = (W - 24) / log.length;
    const bar = Math.min(26, step * 0.66);
    const y = (m) => mid - (m / peak) * ((H - top - bottom) / 2);
    return <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Season arc: final margin of every game, in date order">
        <line x1="20" x2={W} y1={mid} y2={mid} stroke={GRID} strokeWidth="1.2" />
        <text x="0" y={top + 4} fontSize="8" fill={MUTED}>{`+${peak}`}</text>
        <text x="0" y={H - bottom} fontSize="8" fill={MUTED}>{`−${peak}`}</text>
        {log.map((g, i) => {
            const cx = 24 + step * i + step / 2;
            const y0 = y(Math.max(0, g.margin)), y1 = y(Math.min(0, g.margin));
            const color = g.won ? POS : NEG;
            const showName = step >= 34 || i % Math.ceil(34 / step) === 0;
            return <g key={`${g.date}-${g.opponent}`}>
                <rect x={cx - bar / 2} y={y0} width={bar} height={Math.max(1.5, y1 - y0)} rx="1.5" fill={color} fillOpacity={g.venue === "home" ? 0.55 : 0.95} />
                {g.expected != null && <line x1={cx - bar / 2 - 2} x2={cx + bar / 2 + 2} y1={y(g.expected)} y2={y(g.expected)} stroke={INK} strokeWidth="1.2" strokeDasharray="2 1.5" />}
                {g.rank != null && g.rank <= 100 && <text x={cx} y={g.margin >= 0 ? y0 - 2.5 : y1 + 8} fontSize="7.5" fontWeight="600" textAnchor="middle" fill={INK}>{`#${g.rank}`}</text>}
                {showName && <text x={cx} y={H - bottom + 10} fontSize="7.5" textAnchor="middle" fill={MUTED}>{`${VENUE[g.venue] === "at" ? "@" : ""}${String(g.opponent).slice(0, Math.max(5, Math.floor(step / 4.6)))}`}</text>}
                {showName && <text x={cx} y={H - bottom + 19} fontSize="7" textAnchor="middle" fill={MUTED}>{g.score}</text>}
            </g>;
        })}
    </svg>;
}

/* ------------------------------------------------------------------ formula and résumé */

function Formula({ formula, team }) {
    if (!formula?.drivers?.length) return <p className="text-[9.5px] text-slate-500">Needs at least four saved games to compare {team}’s best and worst nights.</p>;
    const lead = formula.drivers[0];
    const t = lead.threshold;
    return <div className="text-[9.5px] leading-[13px]">
        <p className="mb-1 text-[9px] text-slate-500">Biggest gaps between its {formula.basis} ({formula.games} each), in standard deviations</p>
        <table className="w-full"><thead><tr className="text-[8.5px] text-slate-500"><th className="text-left font-medium" /><th className="text-right font-medium">Best</th><th className="text-right font-medium">Worst</th><th className="text-right font-medium">Gap</th></tr></thead>
            <tbody>{formula.drivers.map((d) => <tr key={d.key} className="border-t border-line">
                <td className="py-[1px] text-slate-200">{d.label}{d.direction < 0 ? " ↓" : ""}</td>
                <td className="text-right tabular-nums font-semibold text-slate-100">{one(d.best)}</td>
                <td className="text-right tabular-nums text-slate-400">{one(d.worst)}</td>
                <td className="text-right tabular-nums text-slate-400">{d.effect.toFixed(1)}σ</td>
            </tr>)}</tbody></table>
        {t && <p className="mt-1 rounded-md px-2 py-1 text-slate-200 ring-1 ring-line">
            <span className="font-semibold">The formula:</span> with {lead.label} {t.side} {one(t.cut)}, {rec(t.on.record)} ({signed(t.on.margin)} per game);
            otherwise {rec(t.off.record)} ({signed(t.off.margin)}).
        </p>}
    </div>;
}

function Resume({ resume, profile }) {
    const v = resume.venues || {}, tiers = resume.tiers || {};
    const rows = [
        ["Home · Away · Neutral", `${rec(v.home)} · ${rec(v.away)} · ${rec(v.neutral)}`],
        ["vs top 25 · 50 · 100", `${rec(tiers["top 25"])} · ${rec(tiers["top 50"])} · ${rec(tiers["top 100"])}`],
        ["Within 5 or overtime", rec(resume.close)],
        resume.best_win && ["Best win", `#${resume.best_win.rank} ${resume.best_win.opponent} ${resume.best_win.score} (${resume.best_win.venue})`],
        resume.worst_loss && ["Worst loss", `#${resume.worst_loss.rank} ${resume.worst_loss.opponent} ${resume.worst_loss.score} (${resume.worst_loss.venue})`],
        resume.line && ["Against the line", `${resume.line.covers}-${resume.line.games - resume.line.covers} · ${signed(profile.line?.margin)} per game`],
        profile.late?.games ? ["Final 5:00, within 8", `${signed(profile.late.net)} per game (${profile.late.games})${profile.late.fta ? ` · late FT ${one(profile.late.ft_pct)}%` : ""}`] : null,
        ["By half", `1st ${signed(profile.halves?.first)} · 2nd ${signed(profile.halves?.second)} per game`],
    ].filter(Boolean);
    return <dl className="text-[9.5px] leading-[13px]">{rows.map(([label, value]) => <div key={label} className="flex justify-between gap-2 border-t border-line py-[1px] first:border-t-0">
        <dt className="whitespace-nowrap text-slate-400">{label}</dt><dd className="truncate text-right tabular-nums text-slate-100">{value}</dd></div>)}</dl>;
}

/* ------------------------------------------------------------------ people */

function Rotation({ players }) {
    if (!players?.length) return null;
    return <table className="w-full text-[9.5px] leading-[13px]">
        <thead><tr className="text-[8.5px] text-slate-500">
            {["Player", "", "GP-GS", "MIN", "PTS", "REB", "AST", "GmSc", "TS%", "USG", "On/off", "Late"].map((h, i) =>
                <th key={h || i} className={`font-medium ${i < 2 ? "text-left" : "text-right"}`}>{h}</th>)}
        </tr></thead>
        <tbody>{players.map((p) => <tr key={p.player} className="border-t border-line">
            <td className="whitespace-nowrap py-[1px] pr-1 font-medium text-slate-100">{p.player}</td>
            <td className="pr-1">{p.roles.map((role) => <span key={role} className="mr-0.5 inline-block rounded px-1 text-[7.5px] font-semibold uppercase leading-[11px] tracking-[0.03em]"
                style={{ background: "color-mix(in srgb, var(--viz-away) 16%, transparent)", color: "var(--viz-away)" }}>{role}</span>)}</td>
            <td className="text-right tabular-nums text-slate-400">{p.games}-{p.starts}</td>
            <td className="text-right tabular-nums text-slate-300">{one(p.minutes)}</td>
            <td className="text-right tabular-nums font-semibold text-slate-100">{one(p.points)}</td>
            <td className="text-right tabular-nums text-slate-300">{one(p.rebounds)}</td>
            <td className="text-right tabular-nums text-slate-300">{one(p.assists)}</td>
            <td className="text-right tabular-nums text-slate-300">{one(p.game_score)}</td>
            <td className="text-right tabular-nums text-slate-300">{one(p.ts)}</td>
            <td className="text-right tabular-nums text-slate-300">{one(p.usage)}</td>
            <td className="text-right tabular-nums text-slate-300">{signed(p.on_off_40)}</td>
            <td className="text-right tabular-nums text-slate-300">{p.late_points || "—"}</td>
        </tr>)}</tbody>
    </table>;
}

function Units({ units }) {
    if (!units?.length) return <p className="text-[9.5px] text-slate-500">No five-man unit has 8 minutes together yet.</p>;
    return <table className="w-full text-[9.5px] leading-[13px]">
        <thead><tr className="text-[8.5px] text-slate-500"><th className="text-left font-medium">Five-man unit</th><th className="text-right font-medium">GP</th><th className="text-right font-medium">MIN</th><th className="text-right font-medium">+/-</th><th className="text-right font-medium">Net/100</th></tr></thead>
        <tbody>{units.map((u) => <tr key={u.players.join("|")} className="border-t border-line">
            <td className="py-[1px] pr-1 text-slate-200">{u.players.map(last).join(", ")}{u.closing ? <span className="text-slate-500"> · closed {u.closing}</span> : null}</td>
            <td className="text-right tabular-nums text-slate-400">{u.games}</td>
            <td className="text-right tabular-nums text-slate-300">{one(u.minutes)}</td>
            <td className="text-right tabular-nums text-slate-300">{signed(u.plus_minus, 0)}</td>
            <td className="text-right tabular-nums text-slate-100">{signed(u.net_per_100)}</td>
        </tr>)}</tbody>
    </table>;
}

/* ------------------------------------------------------------------ the page */

export default function TeamProfile({ chapter, data, season, className = "book-sheet booklet-page" }) {
    const profile = data?.profile;
    const kp = data?.kenpom;
    const team = chapter?.team || profile?.team;
    const record = profile?.record || (chapter ? [chapter.wins, chapter.losses] : null);
    const header = <div className="flex items-end justify-between gap-4 border-b border-line pb-1.5">
        <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-500">Season profile · {season || profile?.season}{kp?.conference ? ` · ${kp.conference}` : ""}</p>
            <h2 className="text-[28px] font-semibold leading-8 tracking-[-0.02em] text-slate-100">{team}</h2>
        </div>
        <div className="text-right">
            <p className="text-[24px] font-semibold leading-7 tabular-nums text-slate-100">{rec(record)}</p>
            <p className="text-[9.5px] text-slate-500">{profile?.games || 0} saved {profile?.games === 1 ? "game" : "games"}{kp?.record && kp.record !== rec(record) ? ` · KenPom ${kp.record}` : ""}</p>
        </div>
    </div>;
    if (!profile?.games) return <section className={`${className} flex flex-col gap-2`}>{header}
        <p className="text-[11px] text-slate-500">No saved game pages for {team} yet.</p></section>;
    const m = profile.measures;
    return <section className={`${className} flex flex-col gap-2`} data-profile={team}>
        {header}
        {profile.tags?.length > 0 && <div className="-mt-0.5 flex flex-wrap gap-1">{profile.tags.map((tag, i) => <span key={tag}
            className={`rounded-full px-2 py-[1px] text-[9px] font-semibold ${i === 0 ? "text-[var(--color-on-accent)]" : "text-slate-200 ring-1 ring-line"}`}
            style={i === 0 ? { background: "var(--viz-away)", color: "#fff" } : undefined}>{tag}</span>)}</div>}
        {profile.thesis && <p className="border-l-2 pl-2 text-[14px] leading-6 text-slate-100 print:text-[12px] print:leading-[17px]" style={{ borderColor: "var(--viz-away)" }}>{profile.thesis}</p>}
        {!profile.ranked && <p className="text-[10px] text-slate-500">Percentiles and the March checklist start after {profile.min_games} saved games.</p>}
        <div className="grid grid-cols-6 gap-1.5">
            {kp ? <>
                <Tile label="KenPom" value={`#${kp.rank}`} sub={kp.date ? `as of ${formatDate(kp.date)}` : null} />
                <Tile label="Adj. offense" value={kp.off != null ? one(kp.off) : `#${kp.off_rank}`} sub={`#${kp.off_rank}`} />
                <Tile label="Adj. defense" value={kp.defense != null ? one(kp.defense) : `#${kp.def_rank}`} sub={`#${kp.def_rank}`} />
                <Tile label="Adj. margin" value={signed(kp.net)} sub={kp.luck != null ? `luck ${signed(kp.luck, 3)}` : null} />
                <Tile label="Tempo" value={one(kp.tempo)} sub={kp.tempo_rank ? `#${kp.tempo_rank}` : null} />
                <Tile label="Schedule" value={kp.sos_rank ? `#${kp.sos_rank}` : "—"} sub="KenPom SOS" />
            </> : <>
                <Tile label="Net / 100" value={signed(m.net?.value)} sub={m.net?.rank ? `#${m.net.rank} of ${m.net.of}` : null} />
                <Tile label="Offense / 100" value={one(m.ortg?.value)} sub={m.ortg?.rank ? `#${m.ortg.rank}` : null} />
                <Tile label="Defense / 100" value={one(m.drtg?.value)} sub={m.drtg?.rank ? `#${m.drtg.rank}` : null} />
                <Tile label="Pace" value={one(m.pace?.value)} sub="possessions" />
                <Tile label="Avg margin" value={signed(profile.log.reduce((s, g) => s + g.margin, 0) / profile.log.length)} />
                <Tile label="KenPom" value="—" sub="no snapshot match" />
            </>}
        </div>
        <div className="grid grid-cols-[1.08fr_1fr] gap-4">
            <Section title="Against Division I" note={profile.ranked ? `percentile vs ${profile.population} D-I teams · #rank` : null}>
                {profile.ranked ? <Percentiles measures={m} /> : <p className="text-[9.5px] text-slate-500">Not enough games yet.</p>}
            </Section>
            <Section title="March checklist" note="tournament tests">
                {profile.checklist?.length ? <Checklist items={profile.checklist} /> : <p className="text-[9.5px] text-slate-500">Not enough games yet.</p>}
                {(profile.strengths?.length > 0 || profile.concerns?.length > 0) && <div className="mt-1.5 grid grid-cols-2 gap-2 text-[9px] leading-[12px]">
                    <div><p className="font-semibold" style={{ color: POS }}>Best in class</p>{profile.strengths.map((s) => <p key={s.key} className="text-slate-300">{s.label} · {ordinal(s.pct)}</p>)}</div>
                    <div><p className="font-semibold" style={{ color: NEG }}>Exposed</p>{profile.concerns.map((s) => <p key={s.key} className="text-slate-300">{s.label} · {ordinal(s.pct)}</p>)}</div>
                </div>}
            </Section>
        </div>
        <Section title="Season arc" note="final margin · solid = away or neutral · dashed tick = the line · #rank = top-100 opponent (current KenPom)">
            <SeasonArc log={profile.log} />
        </Section>
        <div className="grid grid-cols-2 gap-4">
            <Section title="Winning formula" note="what its best games share"><Formula formula={profile.formula} team={team} /></Section>
            <Section title="Résumé" note={profile.resume.unrated ? `${profile.resume.unrated} opponents unrated` : "current KenPom ranks"}><Resume resume={profile.resume} profile={profile} /></Section>
        </div>
        <Section title="Who carries it" note={profile.dependency ? `${profile.dependency.player}: ${signed(profile.dependency.on_off_40)} per 40 on court vs off` : "per game · on/off = net per 40, on minus off · late = final-5 points"}>
            <Rotation players={profile.players} />
        </Section>
        <Section title="Most-used lineups"><Units units={profile.units} /></Section>
    </section>;
}
