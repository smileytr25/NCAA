import { percent } from "../../lib/transition";

const polar = (axis, value) => {
    const angle = -Math.PI / 2 + axis * Math.PI / 2;
    return [180 + Math.cos(angle) * value * 1.12, 160 + Math.sin(angle) * value * 1.12];
};
const points = (values) => values.map((value, index) => polar(index, value).join(",")).join(" ");

export default function FourFactorRadar({ data, games }) {
    const ready = data.factors.every((factor) => factor.offense_percentile != null && factor.defense_percentile != null);
    return <div className="grid items-center gap-5 rounded-xl border border-white/10 bg-surface p-5 md:grid-cols-2 sm:p-6">
        <div>
            {ready ? <svg viewBox="0 0 360 325" className="mx-auto w-full max-w-[410px]" role="img" aria-label="Four Factors national percentile radar; higher is better. Exact values in the adjacent table.">
                {[25, 50, 75, 100].map((level) => <g key={level}><polygon points={points([level, level, level, level])} fill="none" stroke="white" strokeOpacity=".09" /><text x="185" y={160 - level * 1.12} fill="var(--color-slate-500)" fontSize="9">{level}</text></g>)}
                {data.factors.map((factor, i) => { const [x, y] = polar(i, 100); return <line key={factor.key} x1="180" y1="160" x2={x} y2={y} stroke="white" strokeOpacity=".08" />; })}
                <polygon points={points(data.factors.map((f) => f.defense_percentile))} fill="var(--color-chart-1)" fillOpacity=".1" stroke="var(--color-chart-1)" strokeWidth="2" strokeDasharray="5 4" />
                <polygon points={points(data.factors.map((f) => f.offense_percentile))} fill="var(--color-accent)" fillOpacity=".16" stroke="var(--color-accent)" strokeWidth="2" />
                {[[180, 25, "Shooting"], [304, 163, "Ball security"], [180, 303, "Rebounding"], [52, 163, "Free throws"]].map(([x, y, text]) => <text key={text} x={x} y={y} textAnchor="middle" fill="var(--color-slate-300)" fontSize="11">{text}</text>)}
            </svg> : <div className="flex min-h-64 items-center justify-center px-5 text-center text-sm leading-6 text-slate-400">{games < 3 ? "The radar appears after three completed games." : "Complete box-score factors are needed to draw the radar."}</div>}
            <div className="flex justify-center gap-5 text-xs"><span className="text-accent">━ Offense</span><span className="text-sky-300">┄ Defense</span></div>
        </div>
        <div><p className="mb-4 text-sm leading-6 text-slate-400">The outer edge means a stronger national percentile. Defense measures shooting allowed, turnovers forced, offensive rebounds allowed, and free throws allowed.</p>
            <table className="w-full text-left text-xs"><thead className="text-slate-500"><tr><th className="py-3 font-normal">Raw factor</th><th className="text-right font-normal">Team</th><th className="text-right font-normal">Opponents</th></tr></thead><tbody>{data.factors.map((factor) => <tr key={factor.key} className="border-t border-white/5"><td className="py-3 text-slate-300">{{ efg: "eFG%", tov: "Turnover %", orb: "Offensive rebound %", ftr: "FT made / FGA" }[factor.key]}</td><td className="text-right tabular-nums text-accent">{percent(factor.offense)}</td><td className="text-right tabular-nums text-sky-300">{percent(factor.defense)}</td></tr>)}</tbody></table>
            <p className="mt-4 text-xs leading-5 text-slate-500">Compared with {data.cohort_size} D-I teams with 3+ games through the selected date. Lower turnovers and lower opponent shooting, rebounding and free-throw rates score higher.</p>
        </div>
    </div>;
}
