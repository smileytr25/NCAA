import { useEffect, useRef, useState } from "react";
import BracketScene from "./BracketScene";
import { Trophy } from "lucide-react";
import { Segmented, TeamMark } from "../ui";
import BracketMatchup from "./BracketMatchup";
import { FINAL_FOUR, bracketSides } from "../../lib/bracketBoard";

const ROUNDS = [[1, "First round"], [2, "Second round"], [3, "Sweet 16"], [4, "Elite Eight"]];
// Every board panel is the same size; the pill moves the board one panel at a time.
const PANEL_HEIGHT = 940;
const PANEL_WIDTH = "100cqw";

// The opening-round game whose winner fills a first-round line: by the winner's name, else by the shared seed.
function feeders(games, region) {
    const opening = games.filter((game) => game.round === 0 && game.region === region);
    const firstRound = games.filter((game) => game.round === 1 && game.region === region).sort((a, b) => a.slot - b.slot);
    const used = new Set();
    const feeds = new Map();
    for (const game of opening) {
        const seed = game.teams[0]?.seed;
        const target = firstRound.find((r1) => !used.has(r1.id) && game.winner && r1.teams.some((team) => team.team === game.winner.team))
            ?? firstRound.find((r1) => !used.has(r1.id) && seed != null && r1.teams.some((team) => team.seed === seed));
        if (target) { used.add(target.id); feeds.set(target.id, game); }
    }
    return { firstRound, feeds, hasOpening: opening.length > 0 };
}

function Column({ label, children }) {
    return <div className="flex w-0 min-w-0 flex-1 flex-col">
        <p className="mb-2 text-[12px] font-medium text-slate-400">{label}</p>
        <div className="flex flex-1 flex-col justify-around gap-2">{children}</div>
    </div>;
}

function RegionPanel({ data, region, mirrored, projected, openingName }) {
    const { firstRound, feeds, hasOpening } = feeders(data.games, region);
    const columns = ROUNDS.map(([round, label]) => <Column key={round} label={label}>
        {(round === 1 ? firstRound : data.games.filter((game) => game.region === region && game.round === round).sort((a, b) => a.slot - b.slot))
            .map((game) => <BracketMatchup key={game.id} game={game} projected={projected} compact />)}
    </Column>);
    // Blank twins of the first-round cards keep each opening game level with the game it feeds.
    if (hasOpening) columns.unshift(<Column key="opening" label={openingName}>
        {firstRound.map((game) => feeds.has(game.id)
            ? <BracketMatchup key={game.id} game={feeds.get(game.id)} projected={projected} compact />
            : <div key={game.id} aria-hidden="true" className="invisible"><BracketMatchup game={game} projected={projected} compact /></div>)}
    </Column>);
    if (mirrored) columns.reverse();
    return <section aria-label={`${region} region`} className="flex h-full min-w-[1080px] flex-col p-4">
        <h3 className={`mb-3 text-lg font-semibold tracking-[-0.015em] text-slate-100 ${mirrored ? "text-right" : ""}`}>{region} region</h3>
        <div className="flex min-h-0 flex-1 gap-4">{columns}</div>
    </section>;
}

function FinalFourPanel({ data, projected }) {
    const semis = data.games.filter((game) => game.round === 5).sort((a, b) => a.slot - b.slot);
    const championship = data.games.find((game) => game.round === 6);
    return <section aria-label="Final Four" className="flex min-w-[1080px] flex-col p-4" style={{ height: PANEL_HEIGHT }}>
        <h3 className="mb-3 text-center text-lg font-semibold tracking-[-0.015em] text-slate-100">Final Four</h3>
        <div className="grid flex-1 grid-cols-3 items-center gap-6">
            <div><p className="mb-2 text-[12px] font-medium text-slate-400">National semifinal</p>{semis[0] && <BracketMatchup game={semis[0]} projected={projected} />}</div>
            <div className="space-y-6">
                <div className="card flex flex-col items-center px-6 py-8 text-center">
                    <Trophy aria-hidden="true" size={20} strokeWidth={1.8} className="text-accent" />
                    <p className="mt-2 text-[13px] font-medium text-slate-400">{projected ? "Projected champion" : "National champion"}</p>
                    {data.champion ? <><div className="mt-5"><TeamMark name={data.champion.team} src={data.champion.logo_url} size="h-20 w-20" /></div><p className="mt-4 text-2xl font-semibold tracking-[-0.02em] text-slate-100">{data.champion.team}</p><p className="mt-1 text-[13px] text-slate-500">No. {data.champion.seed} seed</p></> : <p className="mt-5 text-xl text-slate-500">To be decided</p>}
                </div>
                <div><p className="mb-2 text-[12px] font-medium text-slate-400">National championship</p>{championship && <BracketMatchup game={championship} projected={projected} />}</div>
            </div>
            <div><p className="mb-2 text-right text-[12px] font-medium text-slate-400">National semifinal</p>{semis[1] && <BracketMatchup game={semis[1]} projected={projected} />}</div>
        </div>
    </section>;
}

// The whole bracket as one board: left regions, the Final Four, right regions; two rows of regions.
// The board snap-scrolls one panel at a time in both directions, and the pill jumps between panels.
export default function TournamentBracket({ data, region, onRegionChange, projected }) {
    const [layout, setLayout] = useState("3d");
    const spatial = projected && layout === "3d";
    const board = useRef(null);
    const [left, right] = bracketSides(data);
    const openingName = data.games.filter((game) => game.round === 0).length > 4 ? "Opening Round" : "First Four";
    const position = (name) => name === FINAL_FOUR ? [1, 0] : left.includes(name) ? [0, left.indexOf(name)] : right.includes(name) ? [2, right.indexOf(name)] : null;
    const options = [...left, FINAL_FOUR, ...right].filter(Boolean);

    // The board doesn't scroll by hand; it moves to the panel picked in the pill.
    useEffect(() => {
        const element = board.current;
        const target = position(region);
        if (!element || !target) return;
        const behavior = element.dataset.ready ? "smooth" : "instant";
        element.dataset.ready = "true";
        const row = Math.round(element.scrollTop / PANEL_HEIGHT);
        element.scrollTo({ left: target[0] * element.clientWidth, top: (target[1] ?? row) * PANEL_HEIGHT, behavior });
    });

    const regionCell = (name, column, row) => name && <div key={name} className="overflow-x-auto" style={{ gridColumn: column + 1, gridRow: row + 1, height: PANEL_HEIGHT }}>
        <RegionPanel data={data} region={name} mirrored={column === 2} projected={projected} openingName={openingName} />
    </div>;
    return <section className="bracket-workspace">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <Segmented label="Bracket region" value={region} onChange={onRegionChange} options={options.map((name) => [name, name])} />
            {projected && <Segmented label="Display" options={[["3d", "3D"], ["flat", "Flat"]]} value={layout} onChange={setLayout} />}
        </div>
        {spatial ? <BracketScene options={options} onRegionChange={onRegionChange} data={data} region={region} openingName={openingName}
            bracket={feeders(data.games, region)} rounds={ROUNDS} /> : <div ref={board} aria-label="Tournament bracket" className="card -mx-4 overflow-hidden sm:mx-0"
            style={{ height: PANEL_HEIGHT, boxSizing: "content-box", containerType: "inline-size" }}>
            <div className="grid" style={{ gridTemplateColumns: `repeat(3, ${PANEL_WIDTH})`, gridTemplateRows: `repeat(2, ${PANEL_HEIGHT}px)` }}>
                {left.map((name, row) => regionCell(name, 0, row))}
                <div className="overflow-x-auto" style={{ gridColumn: 2, gridRow: 1 }}><FinalFourPanel data={data} projected={projected} /></div>
                {right.map((name, row) => regionCell(name, 2, row))}
            </div>
        </div>}
    </section>;
}
