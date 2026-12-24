/** The rankings on the phone: AP, NET, or KenPom, each team a row to open. */
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { formatDate, formatNumber } from "../../lib/formatters";
import { Empty, Logo, Segmented, Skeleton, Title } from "../ui";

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
    const rows = (data?.rows || []).slice(0, source === "ap" ? 25 : 68);
    return <>
        <Title title="Rankings" sub={data?.through_date ? `${source === "ap" ? "Poll of" : "Updated"} ${formatDate(data.through_date)}` : null} />
        <Segmented label="Ranking" value={source} onChange={(key) => setParams(key === "ap" ? {} : { source: key }, { replace: true })} options={SOURCES} className="mb-4" />
        {loading && !data ? <Skeleton height={500} /> : error && !data ? <Empty title="Couldn’t load the rankings" onRetry={refresh}>{error}</Empty> : !rows.length ? <Empty title="No rankings yet">{data?.pending ? "The NCAA first publishes this season’s NET in early December." : "This ranking hasn’t been published for the season."}</Empty>
            : <ol className="ph-list">{rows.map((row) => <li key={row.team}><Link to={`/teams/${encodeURIComponent(row.team)}`} className="ph-row ph-press">
                <span className={`court-display w-7 text-right text-[25px] ${row.rank <= 3 ? "text-[var(--color-accent)]" : "text-[var(--ph-dim)]"}`}>{row.rank}</span>
                <Logo name={row.team} src={row.logo_url} size={30} />
                <span className="min-w-0 flex-1"><span className="block truncate text-[16px] font-semibold">{row.team}</span><span className="block truncate text-[12.5px] text-[var(--ph-dim)]">{row.conference || ""}</span></span>
                <span className="text-right ph-num"><span className="block text-[15px] font-semibold">{row.record || `${row.wins ?? "—"}–${row.losses ?? "—"}`}</span><span className="block text-[12px] text-[var(--ph-dim)]">{detail(source, row)}</span></span>
            </Link></li>)}</ol>}
    </>;
}
