import { Link } from "react-router-dom";
import { ArrowUpRight, BookmarkCheck, BookmarkPlus, Play, Sparkles } from "lucide-react";
import { TeamMark } from "../ui";
import WatchOptions, { TvButton } from "../WatchOptions";
import { announceWatching, openPivot, pivotAvailable } from "../../lib/desktop";
import AssessButton from "../companion/AssessButton";
import { formatDate } from "../../lib/api";
import { gameEntry } from "../../lib/marchNotebook";
import { gameSearchQuery, streamingLinks, useStreamingServices, useTv } from "../../lib/streaming";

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

export function FilmStudyCard({ game, showScores, saved, watched, onSave, onDiscard }) {
    return <article className="card min-w-0 p-5 sm:p-6">
        <p className="mb-5 text-[13px] tabular-nums text-slate-500">{formatDate(game.date)}</p>
        <FilmGameDetails game={game} showScores={showScores} saved={saved} watched={watched} onSave={onSave} onDiscard={onDiscard} />
    </article>;
}

export function FilmGameDetails({ game, showScores = true, saved, watched, onSave, onDiscard }) {
    // Your streaming service when it carried the game and still has the recording; otherwise a YouTube search.
    const { selected } = useStreamingServices();
    const service = streamingLinks(game, selected)[0];
    const { tv } = useTv();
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
        <WatchOptions game={game} compact completed serviceButtons={false} className="mt-3" />
        <div className="mt-5 flex flex-wrap items-center gap-1.5">
            <a href={service?.url || game.replay_search_url} target="_blank" rel="noopener noreferrer" onClick={() => announceWatching(game)} title={service ? `Opens ${service.name} searching for this game` : "Searches YouTube for a full-game replay"} className="btn btn-primary btn-sm"><Play aria-hidden="true" size={14} strokeWidth={2.2} />{service ? `Find replay on ${service.name}` : "Find replay"}<ArrowUpRight aria-hidden="true" size={14} strokeWidth={2} className="-ml-0.5 opacity-70" /></a>
            {service && tv && <TvButton tv={tv} service={service} query={gameSearchQuery(game)} replay />}
            {pivotAvailable(game) && <button type="button" onClick={() => openPivot(game)} className="btn btn-accent-ghost btn-sm px-2.5" title="Pivot slides out beside your replay, synced to the game clock, with stats and comments as it goes"><Sparkles aria-hidden="true" size={14} />Watch with Pivot</button>}
            {onSave && <SaveButton saved={saved} onClick={() => onSave(gameEntry(game))}>Save game</SaveButton>}
            {game.box_score_available && <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="btn btn-ghost btn-sm px-2.5">Box score</Link>}
            <AssessButton game={game} />
            {onDiscard && <button type="button" onClick={() => onDiscard(game)} aria-label={`Discard ${game.away_team} vs ${game.home_team} from film room`} className="btn btn-danger-ghost btn-sm ml-auto px-2.5">Discard</button>}
        </div>
    </>;
}
