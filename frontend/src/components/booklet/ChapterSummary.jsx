import { formatDate } from "../../lib/api";

const one = (value) => (value == null ? "—" : Number(value).toFixed(1));

/** A chapter's season summary: KenPom ranks, average four factors, leaders and on-court impact. Used by the booklet page and the exported book. */
export default function ChapterSummary({ data }) {
    if (!data?.games) return null;
    const f = data.factors || {};
    const kp = data.kenpom;
    const opp = data.opponent_rank;
    const oppText = opp ? `avg opponent #${Math.round(opp.average)} at game time (${opp.games} ${opp.games === 1 ? "game" : "games"})` : null;
    const ranks = [
        kp && ["KenPom", `#${kp.rank}`, `as of ${formatDate(kp.date)}`],
        kp && ["Offense", `#${kp.off_rank}`, "adjusted"],
        kp && ["Defense", `#${kp.def_rank}`, "adjusted"],
        kp?.sos_rank ? ["Strength of schedule", `#${kp.sos_rank}`, oppText || "KenPom"]
            : opp && ["Avg opponent KenPom", `#${Math.round(opp.average)}`, `at game time · ${opp.games} ${opp.games === 1 ? "game" : "games"}`],
    ].filter(Boolean);
    return <div className="grid gap-4 lg:grid-cols-2">
        {ranks.length > 0 && <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:col-span-2">
            {ranks.map(([label, value, sub]) => <div key={label} className="rounded-lg bg-canvas/60 px-3 py-2.5 ring-1 ring-line">
                <dt className="text-[11.5px] text-slate-500">{label}</dt>
                <dd className="mt-0.5 text-[20px] font-semibold tabular-nums text-slate-100">{value}</dd>
                <dd className="text-[11.5px] leading-4 text-slate-400">{sub}</dd>
            </div>)}
        </dl>}
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5 lg:col-span-2">
            {[["Points per possession", data.ppp?.toFixed(2)], ["eFG%", one(f.efg)], ["TO%", one(f.tov)], ["OREB%", one(f.orb)], ["FT rate", one(f.ftr)]].map(([label, value]) =>
                <div key={label} className="rounded-lg bg-canvas/60 px-3 py-2.5 ring-1 ring-line"><dt className="text-[11.5px] text-slate-500">{label}</dt><dd className="mt-0.5 text-[16px] font-semibold tabular-nums text-slate-100">{value ?? "—"}</dd></div>)}
        </dl>
        <div><p className="mb-1.5 text-[12.5px] font-medium text-slate-300">Leaders by average Game Score</p>
            <table className="data-table data-table-compact w-full text-[12px] [&_td]:h-8 [&_td]:px-2 [&_th]:px-2"><thead><tr><th>Player</th><th className="num">GP</th><th className="num">MIN</th><th className="num">PTS</th><th className="num">GmSc</th></tr></thead>
                <tbody>{data.leaders.map((p) => <tr key={p.player}><td className="text-slate-200">{p.player}</td><td className="num">{p.games}</td><td className="num">{one(p.minutes)}</td><td className="num">{one(p.points)}</td><td className="num">{one(p.game_score)}</td></tr>)}</tbody></table></div>
        <div><p className="mb-1.5 text-[12.5px] font-medium text-slate-300">On-court impact, 40+ minutes</p>
            {data.impact.length ? <table className="data-table data-table-compact w-full text-[12px] [&_td]:h-8 [&_td]:px-2 [&_th]:px-2"><thead><tr><th>Player</th><th className="num">MIN</th><th className="num">+/-</th><th className="num">Per 40</th></tr></thead>
                <tbody>{data.impact.map((p) => <tr key={p.player}><td className="text-slate-200">{p.player}</td><td className="num">{one(p.minutes)}</td><td className="num">{p.plus_minus > 0 ? "+" : ""}{p.plus_minus}</td><td className="num">{p.per_40 > 0 ? "+" : ""}{one(p.per_40)}</td></tr>)}</tbody></table>
                : <p className="text-[12.5px] text-slate-500">Needs at least 40 minutes of lineup data.</p>}</div>
    </div>;
}
