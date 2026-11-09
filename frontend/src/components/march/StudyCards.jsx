import { Link } from "react-router-dom";
import { TeamMark } from "../ui";
import EvidenceBrief from "./EvidenceBrief";
import WatchOptions from "../WatchOptions";
import { formatDate, formatNumber } from "../../lib/api";
import { gameEntry, teamEntry } from "../../lib/marchNotebook";

const button = "rounded-lg border border-white/15 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-accent/50 hover:text-accent";

function PlayingStyle({ style }) {
    if (!style?.labels?.length) return null;
    return <div className="mt-3"><div className="flex flex-wrap gap-1.5">{style.labels.map((label) => <span key={label} className="rounded-md border border-white/10 px-2 py-1 text-[10px] font-medium text-slate-400">{label}</span>)}</div>{style.description && <p className="mt-2 text-[10px] leading-5 text-slate-500">{style.description}{style.early_sample && style.sample_games > 0 ? ` · Shot mix: ${style.sample_games}-game sample` : ""}</p>}</div>;
}

export function TeamStudyCard({ team, saved, onSave, onFilm, onTrapezoid, onDiscard }) {
    return <article className="flex h-[780px] min-w-0 flex-col overflow-hidden rounded-2xl border border-white/10 bg-surface p-5 sm:p-6">
        <div className="shrink-0">
        <div className="mb-4 flex items-center justify-between gap-3 text-xs text-slate-400"><span>{team.conference}</span><span className="tabular-nums">{team.wins}–{team.losses} overall</span></div>
        <Link to={`/teams/${encodeURIComponent(team.team)}`} className="flex items-center gap-3 hover:text-accent"><TeamMark name={team.team} src={team.logo_url} size="h-12 w-12" /><div className="min-w-0"><h3 className="text-xl font-semibold tracking-tight">{team.team}</h3><p className="mt-1 text-xs font-semibold text-accent">{team.kenpom_rank ? `KenPom #${team.kenpom_rank}` : "KenPom unavailable"}</p></div></Link>
        <PlayingStyle style={team.style} />
        <div className="my-5 grid grid-cols-3 divide-x divide-white/10 rounded-xl border border-white/10 bg-canvas/50 py-3 text-center">{[["Adj. offense", team.off_rating], ["Adj. defense", team.def_rating], ["Tempo", team.tempo]].map(([label, value]) => <div key={label}><p className="text-[9px] uppercase tracking-widest text-slate-500">{label}</p><p className="mt-1 text-sm font-semibold tabular-nums text-white">{formatNumber(value)}</p></div>)}</div>
        </div>
        <EvidenceBrief brief={team.brief} scrollable />
        {team.next_test && <div className="mt-4 shrink-0 border-t border-white/10 pt-4"><p className="text-[10px] uppercase tracking-widest text-slate-500">Next on the calendar</p><p className="mt-1 text-xs leading-5 text-slate-300">{formatDate(team.next_test.date)} · {team.next_test.opponent}{team.next_test.opponent_rank ? ` · KP #${team.next_test.opponent_rank}` : ""}</p></div>}
        <div className="mt-auto flex shrink-0 flex-wrap gap-2 pt-5"><button type="button" onClick={() => onSave(teamEntry(team))} aria-pressed={saved} className={button}>{saved ? "✓ In notebook" : "＋ Track team"}</button><button type="button" onClick={() => onFilm(team.team)} className="px-2 py-2 text-xs font-semibold text-accent">See games →</button>{onDiscard && <button type="button" onClick={() => onDiscard(team)} aria-label={`Discard ${team.team} from team radar`} className="rounded-lg border border-white/15 px-3 py-2 text-xs font-semibold text-slate-400 hover:border-rose-300/50 hover:text-rose-300">Discard</button>}<button type="button" onClick={() => onTrapezoid(team.team)} className="px-2 py-2 text-xs text-slate-400 hover:text-accent">Trapezoid ↗</button><Link to={`/teams/${encodeURIComponent(team.team)}/analytics`} className="px-2 py-2 text-xs text-slate-400 hover:text-white">Analytics ↗</Link></div>
    </article>;
}

export function FilmStudyCard({ game, index, showScores, saved, watched, onSave, onDiscard }) {
    return <article className="grid h-[960px] min-w-0 grid-rows-[minmax(0,1fr)_minmax(0,1fr)] overflow-hidden rounded-2xl border border-white/10 bg-surface lg:h-[540px] lg:grid-cols-[1fr_1fr] lg:grid-rows-1">
        <div className="march-film min-h-0 min-w-0 overflow-y-auto overscroll-contain border-b border-white/10 p-5 sm:p-6 lg:border-r lg:border-b-0">
            <div className="mb-5 flex items-center justify-between gap-3"><span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-accent">Film {String(index + 1).padStart(2, "0")}</span><span className="text-xs text-slate-400">{formatDate(game.date)}</span></div>
            <FilmGameDetails game={game} showScores={showScores} saved={saved} watched={watched} onSave={onSave} onDiscard={onDiscard} />
        </div>
        <div className="flex min-h-0 min-w-0 flex-col p-5 sm:p-6"><p className="mb-3 shrink-0 text-[10px] font-semibold uppercase tracking-[0.16em] text-accent">Worth a watch</p><EvidenceBrief brief={game.brief} showResults={showScores} limit={4} scrollable /></div>
    </article>;
}

export function FilmGameDetails({ game, showScores = true, saved, watched, onSave, onDiscard }) {
    return <>
            <div className="space-y-5">{["away", "home"].map((side) => {
                const name = game[`${side}_team`];
                const profile = game.team_profiles?.[name];
                return <div key={side}><div className="flex items-center gap-3"><TeamMark name={name} src={game[`${side}_logo`]} size="h-10 w-10" /><div className="min-w-0 flex-1"><Link to={`/teams/${encodeURIComponent(name)}`} className="text-base font-semibold text-white hover:text-accent">{name}</Link><p className="mt-0.5 text-xs font-semibold text-accent">{game[`${side}_kenpom_rank`] ? `KenPom #${game[`${side}_kenpom_rank`]}` : "KenPom unavailable"}{profile?.off_rating_rank ? ` · Off #${profile.off_rating_rank}` : ""}{profile?.def_rating_rank ? ` · Def #${profile.def_rating_rank}` : ""}</p></div>{showScores && <span className="text-2xl font-semibold tabular-nums text-white">{game[`${side}_points`]}</span>}</div><PlayingStyle style={profile?.style} /></div>;
            })}</div>
            <p className="mt-4 text-[10px] uppercase tracking-widest text-slate-500">{game.neutral_site ? "Neutral floor" : "Away / home"}{watched ? " · ✓ Studied" : ""}</p>
            <WatchOptions game={game} compact completed />
            <div className="mt-5 flex flex-wrap items-center gap-3"><a href={game.replay_search_url} target="_blank" rel="noopener noreferrer" className="rounded-lg bg-accent px-4 py-2.5 text-xs font-semibold text-on-accent hover:bg-accent-hover">Find replay ↗</a>{game.box_score_available && <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="text-xs text-slate-400 hover:text-accent">Box score →</Link>}{onSave && <button type="button" onClick={() => onSave(gameEntry(game))} aria-pressed={saved} className={button}>{saved ? "✓ In notebook" : "＋ Save game"}</button>}{onDiscard && <button type="button" onClick={() => onDiscard(game)} aria-label={`Discard ${game.away_team} vs ${game.home_team} from film room`} className="rounded-lg border border-white/15 px-3 py-2 text-xs font-semibold text-slate-400 hover:border-rose-300/50 hover:text-rose-300">Discard</button>}</div>
    </>;
}
