/** Every team on the phone, a conference at a time (the five majors first). */
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { conferenceOrder } from "../../tv/tvGames";
import { Empty, Logo, Skeleton, Title } from "../ui";

export default function Teams() {
    const [params, setParams] = useSearchParams();
    const { data, loading, error, refresh } = useApi("/teams");
    const teams = Array.isArray(data) ? data : data?.teams || [];
    const conferences = conferenceOrder(teams.map((team) => team.conference));
    const conference = params.get("conference") || conferences[0];
    const shown = teams.filter((team) => team.conference === conference).sort((a, b) => a.team.localeCompare(b.team));
    return <>
        <Title title="Teams" sub={conference ? `${conference} · ${shown.length} teams` : null} />
        {loading && !data ? <Skeleton height={500} /> : error && !data ? <Empty title="Couldn’t load the teams" onRetry={refresh}>{error}</Empty> : <>
            <div role="tablist" aria-label="Conference" className="ph-chips mb-5">
                {conferences.map((name) => <button key={name} type="button" role="tab" aria-selected={name === conference} className="ph-chip"
                    onClick={() => setParams({ conference: name }, { replace: true })}>{name}</button>)}
            </div>
            <div className="ph-list">{shown.map((team) => <Link key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} className="ph-row ph-press">
                <Logo name={team.team} src={team.logo_url} size={32} />
                <span className="min-w-0 flex-1 truncate text-[16px] font-semibold">{team.team}</span>
            </Link>)}</div>
        </>}
    </>;
}
