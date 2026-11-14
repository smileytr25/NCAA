import { Link } from "react-router-dom";
import { ArrowUpRight, BookmarkCheck, BookmarkPlus, ChevronRight, Play } from "lucide-react";
import { TeamMark } from "../ui";
import EvidenceBrief from "./EvidenceBrief";
import WatchOptions from "../WatchOptions";
import AssessButton from "../companion/AssessButton";
import { formatDate, formatNumber } from "../../lib/api";
import { gameEntry, teamEntry } from "../../lib/marchNotebook";

function PlayingStyle({ style }) {
    if (!style?.labels?.length) return null;
    return <div className="mt-3">
        <div className="flex flex-wrap gap-1.5">{style.labels.map((label) => <span key={label} className="tag">{label}</span>)}</div>
        {style.description && <p className="mt-2 text-[12px] leading-5 text-slate-500">{style.description}{style.early_sample && style.sample_games > 0 ? ` · Shot mix: ${style.sample_games}-game sample` : ""}</p>}
    </div>;
}

function SaveButton({ saved, onClick, children }) {
    return <button type="button" onClick={onClick} aria-pressed={saved} className={`btn btn-sm ${saved ? "btn-secondary text-accent" : "btn-secondary"}`}>
        {saved ? <BookmarkCheck aria-hidden="true" size={15} strokeWidth={2} /> : <BookmarkPlus aria-hidden="true" size={15} strokeWidth={2} />}{saved ? "In notebook" : children}
    </button>;
}

export function TeamStudyCard({ team, saved, onSave, onFilm, onTrapezoid, onDiscard }) {
    return <article className="card flex min-w-0 flex-col p-5">
        <div className="flex items-center justify-between gap-3 text-[13px] text-slate-500"><span className="truncate">{team.conference}</span><span className="shrink-0 tabular-nums">{team.wins}–{team.losses}</span></div>
        <Link to={`/teams/${encodeURIComponent(team.team)}`} className="group mt-3 flex items-center gap-3">
            <TeamMark name={team.team} src={team.logo_url} size="h-11 w-11" />
            <div className="min-w-0"><h3 className="truncate text-[19px] font-semibold tracking-[-0.015em] text-slate-100 transition-colors group-hover:text-accent">{team.team}</h3><p className="text-[13px] font-medium text-accent">{team.kenpom_rank ? `KenPom #${team.kenpom_rank}` : "KenPom unavailable"}</p></div>
        </Link>
        <PlayingStyle style={team.style} />
        <dl className="stat-grid my-5 grid-cols-3 !bg-canvas">{[["Adj. offense", team.off_rating], ["Adj. defense", team.def_rating], ["Tempo", team.tempo]].map(([label, value]) => <div key={label} className="px-3 py-2.5 text-center"><dt className="text-[11px] text-slate-500">{label}</dt><dd className="mt-0.5 text-[15px] font-semibold tabular-nums text-slate-100">{formatNumber(value)}</dd></div>)}</dl>
        <EvidenceBrief brief={team.brief} />
        {team.next_test && <div className="mt-5 border-t border-line pt-4"><p className="text-[12px] text-slate-500">Next on the calendar</p><p className="mt-0.5 text-[13px] leading-5 text-slate-300">{formatDate(team.next_test.date)} · {team.next_test.opponent}{team.next_test.opponent_rank ? ` · KP #${team.next_test.opponent_rank}` : ""}</p></div>}
        <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-5">
            <SaveButton saved={saved} onClick={() => onSave(teamEntry(team))}>Track team</SaveButton>
            <button type="button" onClick={() => onFilm(team.team)} className="btn btn-accent-ghost btn-sm gap-0.5 pr-2">See games<ChevronRight aria-hidden="true" size={15} strokeWidth={2} /></button>
            <div className="ml-auto flex items-center">
                <button type="button" onClick={() => onTrapezoid(team.team)} className="btn btn-ghost btn-sm px-2.5">Trapezoid</button>
                <Link to={`/teams/${encodeURIComponent(team.team)}/analytics`} className="btn btn-ghost btn-sm px-2.5">Analytics</Link>
                {onDiscard && <button type="button" onClick={() => onDiscard(team)} aria-label={`Discard ${team.team} from team radar`} className="btn btn-danger-ghost btn-sm px-2.5">Discard</button>}
            </div>
        </div>
    </article>;
}

export function FilmStudyCard({ game, index, showScores, saved, watched, onSave, onDiscard }) {
    return <article className="card grid min-w-0 overflow-hidden lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="min-w-0 p-5 sm:p-6">
            <div className="mb-5 flex items-center justify-between gap-3"><span className="text-[13px] font-semibold tabular-nums text-accent">Film {String(index + 1).padStart(2, "0")}</span><span className="text-[13px] tabular-nums text-slate-500">{formatDate(game.date)}</span></div>
            <FilmGameDetails game={game} showScores={showScores} saved={saved} watched={watched} onSave={onSave} onDiscard={onDiscard} />
        </div>
        <div className="min-w-0 p-5 shadow-[inset_0_1px_0_var(--color-line)] sm:p-6 lg:shadow-[inset_1px_0_0_var(--color-line)]"><p className="mb-3 text-[13px] font-medium text-slate-400">Worth a watch</p><EvidenceBrief brief={game.brief} showResults={showScores} limit={4} /></div>
    </article>;
}

export function FilmGameDetails({ game, showScores = true, saved, watched, onSave, onDiscard }) {
    return <>
        <div className="space-y-5">{["away", "home"].map((side) => {
            const name = game[`${side}_team`];
            const profile = game.team_profiles?.[name];
            return <div key={side}>
                <div className="flex items-center gap-3">
                    <TeamMark name={name} src={game[`${side}_logo`]} size="h-10 w-10" />
                    <div className="min-w-0 flex-1"><Link to={`/teams/${encodeURIComponent(name)}`} className="text-[16px] font-semibold text-slate-100 transition-colors hover:text-accent">{name}</Link><p className="mt-0.5 text-[13px] tabular-nums text-slate-400">{game[`${side}_kenpom_rank`] ? `KenPom #${game[`${side}_kenpom_rank`]}` : "KenPom unavailable"}{profile?.off_rating_rank ? ` · Off #${profile.off_rating_rank}` : ""}{profile?.def_rating_rank ? ` · Def #${profile.def_rating_rank}` : ""}</p></div>
                    {showScores && <span className="text-2xl font-semibold tabular-nums text-slate-100">{game[`${side}_points`]}</span>}
                </div>
                <PlayingStyle style={profile?.style} />
            </div>;
        })}</div>
        <p className="mt-5 text-[13px] text-slate-500">{game.neutral_site ? "Neutral floor" : "Away / home"}{watched ? " · Studied" : ""}</p>
        <WatchOptions game={game} compact completed className="mt-3" />
        <div className="mt-5 flex flex-wrap items-center gap-1.5">
            <a href={game.replay_search_url} target="_blank" rel="noopener noreferrer" className="btn btn-primary btn-sm"><Play aria-hidden="true" size={14} strokeWidth={2.2} />Find replay<ArrowUpRight aria-hidden="true" size={14} strokeWidth={2} className="-ml-0.5 opacity-70" /></a>
            {onSave && <SaveButton saved={saved} onClick={() => onSave(gameEntry(game))}>Save game</SaveButton>}
            {game.box_score_available && <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="btn btn-ghost btn-sm px-2.5">Box score</Link>}
            <AssessButton game={game} />
            {onDiscard && <button type="button" onClick={() => onDiscard(game)} aria-label={`Discard ${game.away_team} vs ${game.home_team} from film room`} className="btn btn-danger-ghost btn-sm ml-auto px-2.5">Discard</button>}
        </div>
    </>;
}
