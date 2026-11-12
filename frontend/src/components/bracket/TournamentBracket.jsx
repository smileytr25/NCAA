import { Trophy } from "lucide-react";
import { SectionHeading, TeamMark } from "../ui";
import BracketMatchup from "./BracketMatchup";

const rounds = [[1, "First round"], [2, "Second round"], [3, "Sweet 16"], [4, "Elite Eight"]];

export default function TournamentBracket({ data, region, projected }) {
    const firstFour = data.games.filter((game) => game.round === 0);
    const semis = data.games.filter((game) => game.round === 5);
    const championship = data.games.find((game) => game.round === 6);
    // Twelve games means the 76-team field; four is the traditional First Four.
    const expanded = firstFour.length > 4;
    const openingName = expanded ? "Opening Round" : "First Four";
    const openingCaption = expanded
        ? `${projected ? "Projected" : "Actual"}: ${firstFour.length * 2} teams play ${firstFour.length} games for the last spots in the 64-team bracket`
        : `${projected ? "Projected" : "Actual"} opening games feeding the regional brackets`;
    return <>
        <section>
            <SectionHeading title={`${region} region`} caption="Each path to the Final Four. Scroll sideways to see every round." />
            <div className="edge-fade -mx-4 overflow-x-auto px-4 pb-3 sm:mx-0 sm:px-0" tabIndex={0} aria-label={`${region} bracket, scroll horizontally`}>
                <div key={region} className="grid min-w-[1000px] grid-cols-4 gap-6" style={{ animation: "fade-rise 380ms var(--ease-arrive) both" }}>{rounds.map(([round, label]) => <div key={round} className="flex flex-col">
                    <p className="mb-3 text-[13px] font-medium text-slate-400">{label}</p>
                    <div className="flex flex-1 flex-col justify-around gap-3">{data.games.filter((game) => game.region === region && game.round === round).sort((a, b) => a.slot - b.slot).map((game) => <BracketMatchup key={game.id} game={game} projected={projected} />)}</div>
                </div>)}</div>
            </div>
        </section>
        {!!firstFour.length && <section className="mt-14"><SectionHeading title={openingName} caption={openingCaption} /><div className="stagger grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{firstFour.map((game) => <div key={game.id}><p className="mb-2 text-[13px] text-slate-500">{game.region}{game.teams[0]?.seed ? ` · ${game.teams[0].seed} seed` : ""}</p><BracketMatchup game={game} projected={projected} /></div>)}</div></section>}
        <section className="mt-14">
            <SectionHeading title="The championship path" caption={projected ? "Every winner advances from a model prediction using the same frozen inputs." : "Final Four and championship results through the selected date."} />
            <div className="grid items-center gap-6 lg:grid-cols-[1fr_1fr_0.9fr]">
                <div className="space-y-3"><p className="text-[13px] font-medium text-slate-400">Final Four</p>{semis.map((game) => <BracketMatchup key={game.id} game={game} projected={projected} />)}</div>
                <div className="space-y-3"><p className="text-[13px] font-medium text-slate-400">National championship</p>{championship && <BracketMatchup game={championship} projected={projected} />}</div>
                <div className="card flex flex-col items-center px-6 py-8 text-center">
                    <Trophy aria-hidden="true" size={20} strokeWidth={1.8} className="text-accent" />
                    <p className="mt-2 text-[13px] font-medium text-slate-400">{projected ? "Projected champion" : "National champion"}</p>
                    {data.champion ? <><div className="mt-5"><TeamMark name={data.champion.team} src={data.champion.logo_url} size="h-20 w-20" /></div><p className="mt-4 text-2xl font-semibold tracking-[-0.02em] text-slate-100">{data.champion.team}</p><p className="mt-1 text-[13px] text-slate-500">No. {data.champion.seed} seed</p></> : <p className="mt-5 text-xl text-slate-500">To be decided</p>}
                </div>
            </div>
        </section>
    </>;
}
