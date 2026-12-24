/** Every team, a conference at a time: move along the conferences, then down into its teams. */
import { useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { conferenceOrder } from "../tvGames";
import { Logo, Message, ScreenTitle, Skeleton, TvLink } from "../ui";

export default function Teams() {
    const [params, setParams] = useSearchParams();
    const { data, loading, error, refresh } = useApi("/teams");
    const teams = Array.isArray(data) ? data : data?.teams || [];
    const conferences = conferenceOrder(teams.map((team) => team.conference));
    const conference = params.get("conference") || conferences[0];
    const shown = teams.filter((team) => team.conference === conference).sort((a, b) => a.team.localeCompare(b.team));
    const choose = (name) => name !== conference && setParams({ conference: name }, { replace: true });
    return <>
        <ScreenTitle title="Teams" caption={conference ? `${conference} · ${shown.length} teams` : " "} />
        {loading && !data ? <Skeleton height={42} /> : <div role="tablist" aria-label="Conference" className="tv-row-scroller">
            {conferences.map((name) => <button key={name} type="button" role="tab" aria-selected={name === conference}
                className="tv-chip tv-chip-short tv-focusable" data-focus-key={`conf:${name}`} data-autofocus={name === conference ? "" : undefined}
                onFocus={() => choose(name)} onClick={() => choose(name)}>{name}</button>)}
        </div>}
        {error && !data ? <Message title="Couldn’t load the teams" onRetry={refresh}>{error}</Message>
            : <div className="tv-grid mt-11 grid-cols-4">{shown.map((team) => <TvLink key={team.team} to={`/teams/${encodeURIComponent(team.team)}`} focusKey={`team:${team.team}`}
                className="tv-card flex flex-col items-center gap-3 px-3 py-5 text-center">
                <Logo name={team.team} src={team.logo_url} size={56} />
                <span className="line-clamp-2 text-[15px] font-semibold leading-5">{team.team}</span>
            </TvLink>)}</div>}
    </>;
}
