/** The rankings, one system at a time (moving across the tabs switches), as two columns of teams to open. */
import { useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { formatDate, formatNumber } from "../../lib/formatters";
import { Logo, Message, ScreenTitle, Skeleton, Tabs, TvLink } from "../ui";

const SOURCES = [["ap", "AP Top 25"], ["net", "NET"], ["kenpom", "KenPom"]];

function detail(source, row) {
    if (source === "ap") return row.points != null ? `${row.points} pts` : null;
    if (source === "net") return row.quad1_wins != null ? `Q1 ${row.quad1_wins}–${row.quad1_losses}` : null;
    return row.net_rating != null ? `${Number(row.net_rating) > 0 ? "+" : ""}${formatNumber(row.net_rating)}` : null;
}

export default function Rankings() {
    const [params, setParams] = useSearchParams();
    const source = params.get("source") || "ap";
    const { data, loading, error, refresh } = useApi("/rankings", { source });
    const rows = (data?.rows || []).slice(0, source === "ap" ? 25 : 50);
    const half = Math.ceil(rows.length / 2);
    const columns = [rows.slice(0, half), rows.slice(half)];
    return <>
        <ScreenTitle title="Rankings" caption={data?.through_date ? `${source === "ap" ? "Poll of" : "Updated"} ${formatDate(data.through_date)}` : " "} />
        <Tabs label="Ranking" value={source} onChange={(key) => setParams(key === "ap" ? {} : { source: key }, { replace: true })} options={SOURCES} className="mb-6" focusPrefix="source" />
        {loading && !data ? <div className="grid grid-cols-2 gap-x-6 gap-y-2">{Array.from({ length: 10 }, (_, i) => <Skeleton key={i} height={58} />)}</div>
            : error && !data ? <Message title="Couldn’t load the rankings" onRetry={refresh}>{error}</Message>
            : !rows.length ? <Message title="No rankings yet">{data?.pending ? "The NCAA first publishes this season’s NET in early December." : "This ranking hasn’t been published for the season."}</Message>
            : <div className="grid grid-cols-2 gap-x-6">{columns.map((column, i) => <ol key={i} className="flex flex-col gap-2">
                {column.map((row) => <li key={row.team}>
                    <TvLink to={`/teams/${encodeURIComponent(row.team)}`} focusKey={`rank:${source}:${row.team}`} className="tv-card flex items-center gap-4 px-4 py-2.5">
                        <span className={`court-display w-9 text-right text-[28px] ${row.rank <= 3 ? "text-[var(--color-accent)]" : "text-[var(--tv-dim)]"}`}>{row.rank}</span>
                        <Logo name={row.team} src={row.logo_url} size={36} />
                        <span className="min-w-0 flex-1">
                            <span className="block truncate text-[16px] font-semibold">{row.team}</span>
                            <span className="block truncate text-[12.5px] text-[var(--tv-dim)]">{row.conference || ""}</span>
                        </span>
                        <span className="text-right tv-num">
                            <span className="block text-[15px] font-semibold">{row.record || `${row.wins ?? "—"}–${row.losses ?? "—"}`}</span>
                            <span className="block text-[12px] text-[var(--tv-dim)]">{detail(source, row)}</span>
                        </span>
                    </TvLink>
                </li>)}
            </ol>)}</div>}
    </>;
}
