import { Link } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { formatDate } from "../lib/api";
import { DataState, GameSummary, PageShell, SectionHeading, TeamMark } from "../components/ui";

function Home() {
    const { data, loading, error } = useApi("/overview");
    const summary = data?.summary;

    return (
        <PageShell>
            <section className="grid gap-8 border-b border-white/10 pb-12 lg:grid-cols-[1.3fr_0.7fr] lg:items-end">
                <div>
                    <p className="mb-5 text-xs font-semibold uppercase tracking-[0.25em] text-[#e4ba73]">College basketball, in context</p>
                    <h1 className="max-w-4xl text-5xl font-semibold leading-[1.05] tracking-[-0.055em] text-white sm:text-7xl">Every game has a bigger picture.</h1>
                    <p className="mt-6 max-w-2xl text-base leading-7 text-slate-400">Results, rankings, team form, and player production in one place. Follow the season from the opening tip to the tournament field.</p>
                    <div className="mt-8 flex flex-wrap gap-3">
                        <Link to="/today" className="rounded-lg bg-[#e4ba73] px-5 py-3 text-sm font-semibold text-[#101722] hover:bg-[#f6d29a]">Explore games →</Link>
                        <Link to="/rankings" className="rounded-lg border border-white/20 px-5 py-3 text-sm font-semibold text-white hover:border-white/40">See rankings</Link>
                    </div>
                </div>
                <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-white/10 bg-white/10">
                    <div className="bg-[#141c2a] p-5"><p className="text-xs uppercase tracking-widest text-slate-500">Latest stored slate</p><p className="mt-3 text-3xl font-semibold text-white">{formatDate(summary?.latest_game_date)}</p></div>
                    <div className="bg-[#141c2a] p-5"><p className="text-xs uppercase tracking-widest text-slate-500">Finals</p><p className="mt-3 text-3xl font-semibold text-white">{summary?.latest_game_count ?? "—"}</p></div>
                    <div className="bg-[#141c2a] p-5"><p className="text-xs uppercase tracking-widest text-slate-500">D-I teams</p><p className="mt-3 text-3xl font-semibold text-white">{summary?.team_count ?? "—"}</p></div>
                    <div className="bg-[#141c2a] p-5"><p className="text-xs uppercase tracking-widest text-slate-500">NET through</p><p className="mt-3 text-xl font-semibold text-white">{formatDate(summary?.net_through_date)}</p></div>
                </div>
            </section>

            <DataState loading={loading} error={error}>
                <div className="mt-12 grid gap-10 lg:grid-cols-[1.45fr_0.75fr]">
                    <section>
                        <SectionHeading title="Around the court" caption="Latest stored final scores" link="/today" linkText="Browse by date" />
                        <div className="grid gap-3 sm:grid-cols-2">{data?.recent_games?.map((game) => <GameSummary key={game.gameid} game={game} />)}</div>
                    </section>
                    <section>
                        <SectionHeading title={data?.ranking_label || "Rankings"} caption={data?.ranking_through_date ? `AP poll through ${formatDate(data.ranking_through_date)}` : "Latest available rankings"} link="/rankings" />
                        <div className="overflow-hidden rounded-xl border border-white/10 bg-[#141c2a]">
                            {data?.top_25?.map((team) => (
                                <Link to={`/teams/${encodeURIComponent(team.team)}`} key={team.team} className="flex items-center gap-3 border-b border-white/5 px-4 py-3 last:border-0 hover:bg-white/5">
                                    <span className="w-6 text-sm font-semibold tabular-nums text-[#e4ba73]">{team.rank}</span>
                                    <TeamMark name={team.team} src={team.logo_url} size="h-7 w-7" />
                                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-white">{team.team}</span>
                                    <span className="text-xs tabular-nums text-slate-500">{team.wins}–{team.losses}</span>
                                </Link>
                            ))}
                        </div>
                    </section>
                </div>
            </DataState>
            <section className="mt-14 grid gap-3 md:grid-cols-3">
                {[["01", "Compare teams", "Start with form, efficiency, and recent games.", "/matchup"], ["02", "Find the leaders", "The best individual and team performances.", "/stats"], ["03", "Follow conferences", "See how league races are shaping up.", "/conferences"]].map(([number, title, copy, href]) => (
                    <Link key={number} to={href} className="rounded-xl border border-white/10 bg-[#141c2a] p-6 hover:border-[#e4ba73]/50">
                        <p className="text-xs font-semibold tracking-widest text-[#e4ba73]">{number}</p><h2 className="mt-7 text-xl font-semibold text-white">{title}</h2><p className="mt-2 text-sm leading-6 text-slate-400">{copy}</p><span className="mt-6 inline-block text-sm text-[#e4ba73]">Explore →</span>
                    </Link>
                ))}
            </section>
        </PageShell>
    );
}

export default Home;
