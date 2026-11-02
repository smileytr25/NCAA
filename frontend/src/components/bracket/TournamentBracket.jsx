import { SectionHeading, TeamMark } from "../ui";
import BracketMatchup from "./BracketMatchup";

const rounds = [[1, "First round"], [2, "Second round"], [3, "Sweet 16"], [4, "Elite Eight"]];

export default function TournamentBracket({ data, region, projected }) {
    const firstFour = data.games.filter((game) => game.round === 0);
    const semis = data.games.filter((game) => game.round === 5);
    const championship = data.games.find((game) => game.round === 6);
    return <>
        <section className="rounded-2xl border border-white/10 bg-[#121a28] p-4 sm:p-6"><SectionHeading title={`${region} region`} caption="Follow each path to the Final Four · scroll horizontally to see every round" />
            <div className="overflow-x-auto pb-3" tabIndex={0} aria-label={`${region} bracket, scroll horizontally`}><div className="grid min-w-[1050px] grid-cols-4 gap-5">{rounds.map(([round, label]) => <div key={round} className="flex flex-col"><p className="mb-4 text-[10px] font-semibold uppercase tracking-widest text-[#e4ba73]">{label}</p><div className={`flex flex-1 flex-col justify-around gap-4 ${round > 1 ? "border-l border-[#e4ba73]/15 pl-4" : ""}`}>{data.games.filter((game) => game.region === region && game.round === round).sort((a, b) => a.slot - b.slot).map((game) => <BracketMatchup key={game.id} game={game} projected={projected} />)}</div></div>)}</div></div>
        </section>
        {!!firstFour.length && <section className="mt-10"><SectionHeading title="First Four" caption={`${projected ? "Projected" : "Actual"} opening games feeding the regional brackets`} /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{firstFour.map((game) => <div key={game.id}><p className="mb-2 text-xs text-slate-500">{game.region}</p><BracketMatchup game={game} projected={projected} /></div>)}</div></section>}
        <section className="mt-10"><SectionHeading title="The championship path" caption={projected ? "Every winner advances from a model prediction using the same frozen inputs." : "Final Four and championship results through the selected date."} /><div className="grid items-center gap-5 lg:grid-cols-[1fr_1fr_0.8fr]"><div className="space-y-4"><p className="text-xs uppercase tracking-wider text-slate-500">Final Four</p>{semis.map((game) => <BracketMatchup key={game.id} game={game} projected={projected} />)}</div><div><p className="mb-4 text-xs uppercase tracking-wider text-slate-500">National championship</p>{championship && <BracketMatchup game={championship} projected={projected} />}</div><div className="rounded-2xl border border-[#e4ba73]/30 bg-[#e4ba73]/5 p-6 text-center"><p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#e4ba73]">{projected ? "Projected champion" : "National champion"}</p>{data.champion ? <><div className="mt-5 flex justify-center"><TeamMark name={data.champion.team} src={data.champion.logo_url} size="h-16 w-16" /></div><p className="mt-4 text-xl font-semibold text-white">{data.champion.team}</p><p className="mt-2 text-xs text-slate-500">No. {data.champion.seed} seed</p></> : <p className="mt-5 text-xl text-slate-500">To be decided</p>}</div></div></section>
    </>;
}
