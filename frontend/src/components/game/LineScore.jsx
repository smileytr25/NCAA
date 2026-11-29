import { TeamMark } from "../ui";
import { lineScoreColumns } from "../../lib/gameCenter";

/** Points by half (and overtime) for both teams, with the total. */
export default function LineScore({ teams, logos }) {
    if (!teams?.away?.linescores?.length && !teams?.home?.linescores?.length) return null;
    const columns = lineScoreColumns(teams);
    return <table className="mx-auto mt-6 text-[13px] tabular-nums">
        <caption className="sr-only">Score by half</caption>
        <thead><tr className="text-[11.5px] font-medium text-slate-500">
            <th scope="col" className="pb-1.5 pr-6 text-left font-medium"><span className="sr-only">Team</span></th>
            {columns.map((name) => <th key={name} scope="col" className="w-11 pb-1.5 text-center font-medium">{name}</th>)}
            <th scope="col" className="w-12 pb-1.5 text-center font-semibold text-slate-400">T</th>
        </tr></thead>
        <tbody>{["away", "home"].map((side) => {
            const team = teams[side];
            if (!team) return null;
            return <tr key={side} className="border-t border-line">
                <th scope="row" className="py-1.5 pr-6 text-left font-medium text-slate-200">
                    <span className="flex items-center gap-2"><TeamMark name={team.name} src={logos?.[team.name] || team.logo} size="h-5 w-5" />{team.abbreviation || team.name}</span>
                </th>
                {columns.map((name, i) => <td key={name} className="py-1.5 text-center text-slate-300">{team.linescores[i] ?? "–"}</td>)}
                <td className="py-1.5 text-center font-semibold text-slate-100">{team.score ?? "–"}</td>
            </tr>;
        })}</tbody>
    </table>;
}
