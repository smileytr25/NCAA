import { TeamMark } from "../ui";
import { crewText, edgeText, lineRows, movementText, siteText, travelText } from "../../lib/gameContext";

/*
 * The game beside our forecast: the betting market, Kalshi, T-Rank, the trip each team made, and the officials.
 * Every block is optional; the panel renders nothing when the context has none of them.
 */

function Block({ title, children }) {
    return <div className="min-w-0">
        <p className="text-[12px] font-medium uppercase tracking-[0.06em] text-slate-500">{title}</p>
        <div className="mt-2 text-[13px] leading-5 text-slate-300">{children}</div>
    </div>;
}

function Lines({ context }) {
    const rows = lineRows(context);
    if (!rows.length) return null;
    const movement = movementText(context);
    const edge = context.model && context.market ? edgeText(context) : null;
    return <Block title="Lines">
        <div className="table-wrap"><table className="data-table min-w-[420px] text-[13px]">
            <thead><tr><th>Source</th><th>Spread</th><th className="num">Total</th><th>To win</th></tr></thead>
            <tbody>{rows.map((row) => <tr key={row.label}>
                <td><span className="font-medium text-slate-100">{row.label}</span>{row.note && <span className="block text-[11.5px] text-slate-500">{row.note}</span>}</td>
                <td className="tabular-nums">{row.line ?? "—"}</td>
                <td className="num">{row.total ?? "—"}</td>
                <td className="tabular-nums">{row.chance ?? "—"}</td>
            </tr>)}</tbody>
        </table></div>
        {(movement || edge) && <p className="mt-2 text-[12.5px] text-slate-400">{[movement, edge].filter(Boolean).join(". ")}</p>}
    </Block>;
}

function Travel({ context, logos }) {
    const travel = context.travel;
    if (!travel) return null;
    const teams = [context.away_team, context.home_team].map((name) => [name, travelText(travel.teams?.[name])]).filter(([, text]) => text);
    return <Block title="Site and travel">
        {siteText(travel) && <p className="text-slate-200">{siteText(travel)}</p>}
        <ul className="mt-1.5 space-y-1">{teams.map(([name, text]) => <li key={name} className="flex items-start gap-2">
            <TeamMark name={name} src={logos?.[name]} size="mt-0.5 h-4 w-4" /><span><span className="font-medium text-slate-100">{name}</span> · {text}</span>
        </li>)}</ul>
    </Block>;
}

function Officials({ context }) {
    const crew = context.officials;
    if (!crew?.officials?.length) return null;
    return <Block title="Officials">
        <p>{crew.officials.map((o) => o.official + (o.fouls_above_average != null ? ` (${o.fouls_above_average > 0 ? "+" : ""}${o.fouls_above_average})` : "")).join(" · ")}</p>
        <p className="mt-1 text-[12.5px] text-slate-400">{crewText(crew)}</p>
    </Block>;
}

export default function GameContext({ context, logos }) {
    if (!context) return null;
    const lines = lineRows(context).length > 0;
    if (!lines && !context.travel && !context.officials?.officials?.length) return null;
    return <section aria-label="Lines, travel and officials" className="card mt-5 grid gap-6 px-5 py-6 sm:px-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        {lines && <Lines context={context} />}
        <div className="grid content-start gap-6">
            <Travel context={context} logos={logos} />
            <Officials context={context} />
        </div>
        <p className="text-[11.5px] leading-4 text-slate-500 lg:col-span-2">Market: the median of every sportsbook on file (ESPN, CollegeBasketballData and The Odds API), with the bookmakers’ margin removed from the chance to win. Kalshi is a public prediction market. T-Rank is Bart Torvik’s rating, as of the day before the game. Officials’ numbers are fouls per 40 minutes above an average crew, from a ridge fit on this season and last.</p>
    </section>;
}
