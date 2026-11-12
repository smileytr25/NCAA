import { percent } from "../../lib/transition";

const polar = (axis, value) => {
    const angle = -Math.PI / 2 + axis * Math.PI / 2;
    return [180 + Math.cos(angle) * value * 1.12, 160 + Math.sin(angle) * value * 1.12];
};
const points = (values) => values.map((value, index) => polar(index, value).join(",")).join(" ");
const LABELS = { efg: "eFG%", tov: "Turnover %", orb: "Offensive rebound %", ftr: "FT made / FGA" };

export default function FourFactorRadar({ data, games }) {
    const ready = data.factors.every((factor) => factor.offense_percentile != null && factor.defense_percentile != null);
    return <div className="card grid items-center gap-8 p-5 sm:p-7 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
            {ready ? <svg viewBox="0 0 360 325" className="mx-auto w-full max-w-[400px]" role="img" aria-label="Four Factors national percentile radar; higher is better. Exact values in the adjacent table.">
                {[25, 50, 75, 100].map((level) => <g key={level}><polygon points={points([level, level, level, level])} fill="none" stroke="white" strokeOpacity={level === 100 ? 0.14 : 0.07} /><text x="186" y={157 - level * 1.12} fill="var(--color-slate-600)" fontSize="10">{level}</text></g>)}
                {data.factors.map((factor, i) => { const [x, y] = polar(i, 100); return <line key={factor.key} x1="180" y1="160" x2={x} y2={y} stroke="white" strokeOpacity=".07" />; })}
                <polygon points={points(data.factors.map((f) => f.defense_percentile))} fill="var(--color-chart-1)" fillOpacity=".12" stroke="var(--color-chart-1)" strokeWidth="2" strokeLinejoin="round" strokeDasharray="5 4" style={{ animation: "fade-in 600ms var(--ease-arrive) both" }} />
                <polygon points={points(data.factors.map((f) => f.offense_percentile))} fill="var(--color-accent)" fillOpacity=".18" stroke="var(--color-accent)" strokeWidth="2" strokeLinejoin="round" style={{ animation: "fade-in 600ms var(--ease-arrive) 120ms both" }} />
                {[[180, 22, "Shooting"], [308, 164, "Ball security"], [180, 306, "Rebounding"], [52, 164, "Free throws"]].map(([x, y, text]) => <text key={text} x={x} y={y} textAnchor="middle" fill="var(--color-slate-300)" fontSize="12" fontWeight="500">{text}</text>)}
            </svg> : <div className="flex min-h-64 items-center justify-center px-5 text-center text-sm leading-6 text-slate-400">{games < 3 ? "The radar appears after three completed games." : "Complete box-score factors are needed to draw the radar."}</div>}
            <div className="mt-2 flex justify-center gap-5 text-[13px] text-slate-400"><span className="inline-flex items-center gap-2"><i className="h-0.5 w-4 rounded bg-accent" />Offense</span><span className="inline-flex items-center gap-2"><i className="h-0 w-4 border-t-2 border-dashed border-chart-1" />Defense</span></div>
        </div>
        <div>
            <p className="mb-5 text-[14px] leading-6 text-slate-400">Further out means a stronger national percentile. Defense measures shooting allowed, turnovers forced, offensive rebounds allowed, and free throws allowed.</p>
            <table className="data-table data-table-compact text-[13px]">
                <thead><tr><th className="!pl-0">Factor</th><th className="num">Team</th><th className="num !pr-0">Opponents</th></tr></thead>
                <tbody>{data.factors.map((factor) => <tr key={factor.key} className="hover:!bg-transparent"><td className="!pl-0 text-slate-300">{LABELS[factor.key]}</td><td className="num font-semibold !text-accent">{percent(factor.offense)}</td><td className="num !pr-0 font-semibold !text-chart-1">{percent(factor.defense)}</td></tr>)}</tbody>
            </table>
            <p className="mt-5 text-[12px] leading-5 text-slate-500">Compared with {data.cohort_size} D-I teams with 3+ games through the selected date. Lower turnovers and lower opponent shooting, rebounding, and free-throw rates score higher.</p>
        </div>
    </div>;
}
