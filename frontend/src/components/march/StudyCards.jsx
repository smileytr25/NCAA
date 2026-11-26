import { Link } from "react-router-dom";
import { ArrowUpRight, BookmarkCheck, BookmarkPlus, Play } from "lucide-react";
import { TeamMark } from "../ui";
import EvidenceBrief from "./EvidenceBrief";
import WatchOptions from "../WatchOptions";
import AssessButton from "../companion/AssessButton";
import { formatDate } from "../../lib/api";
import { gameEntry } from "../../lib/marchNotebook";

function PlayingStyle({ style }) {
    if (!style?.labels?.length) return null;
    return <div className="mt-3">
        <div className="flex flex-wrap gap-1.5">{style.labels.map((label) => <span key={label} className="tag">{label}</span>)}</div>
        {style.description && <p className="mt-2 text-[12px] leading-5 text-slate-500">{style.description}{style.early_sample && style.sample_games > 0 ? ` · Shot mix: ${style.sample_games}-game sample` : ""}</p>}
    </div>;
}

function SaveButton({ saved, onClick, children }) {
    return <button type="button" onClick={onClick} aria-pressed={saved} className={`btn btn-sm ${saved ? "btn-secondary text-accent" : "btn-secondary"}`}>
        {saved ? <BookmarkCheck aria-hidden="true" size={15} strokeWidth={2} /> : <BookmarkPlus aria-hidden="true" size={15} strokeWidth={2} />}{saved ? "Saved" : children}
    </button>;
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
        <p className="mt-5 text-[13px] text-slate-500">{game.neutral_site ? "Neutral floor" : "Away / home"}{watched ? " · Watched" : ""}</p>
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
