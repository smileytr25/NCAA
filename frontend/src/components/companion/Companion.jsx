import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Check, Circle, LoaderCircle, Maximize2, Minimize2, Minus, PanelRight, RotateCcw, SendHorizontal } from "lucide-react";
import { useCompanion } from "../../context/CompanionContext";
import { assessmentRecord } from "../../lib/marchNotebook";
import { formatDate } from "../../lib/api";
import { useApi } from "../../hooks/useApi";
import { MatchupColors } from "../../context/TeamColorsContext";
import { TeamMark } from "../ui/Media";
import PivotSignal from "./PivotSignal";
import AiAssessmentCard from "./AiAssessmentCard";
import PivotButton, { PivotBadge } from "./PivotButton";

const STEPS = [["queued", "Queued"], ["building_context", "Gathering game evidence"], ["generating", "Writing the answer"], ["validating", "Checking every citation"]];
// Starting points for a question; any question about the game works.
const SUGGESTIONS = ["What’s your read on this game?", "Why did the winner win?", "What should I watch for on film?", "How did this compare with the pregame forecast?"];

function moodFor(job, pending) {
    if (pending || (job && !job.terminal)) return "working";
    if (job?.status === "complete") return "done";
    if (job?.status === "failed") return "concerned";
    return "idle";
}

function Stages({ job }) {
    const current = STEPS.findIndex(([key]) => key === (job?.stage || "queued"));
    return <><PivotSignal busy /><ol className="mt-4 space-y-2" aria-label="Assessment progress">{STEPS.map(([key, label], index) => {
        const done = index < current, active = index === current;
        return <li key={key} className={`flex items-center gap-2.5 text-[13px] ${active ? "text-slate-100" : done ? "text-slate-400" : "text-slate-600"}`} aria-current={active ? "step" : undefined}>
            {done ? <Check aria-hidden="true" size={15} className="text-positive" /> : active ? <LoaderCircle aria-hidden="true" size={15} className="animate-spin text-accent" /> : <Circle aria-hidden="true" size={15} />}{label}
        </li>;
    })}</ol></>;
}

function Ask({ onAsk, disabled, first, question, setQuestion }) {
    const send = (text) => { if (text.trim()) { onAsk(text.trim()); setQuestion(""); } };
    return <form className={first ? "mt-4" : "mt-4 border-t border-line pt-4"} onSubmit={(event) => { event.preventDefault(); send(question); }}>
        <label htmlFor="pivot-question" className="text-[12px] font-medium text-slate-400">{first ? "Ask Pivot about this game" : "Ask another question"}</label>
        <div className="pivot-compose">
            <textarea id="pivot-question" value={question} onChange={event=>setQuestion(event.target.value)}
                rows={3} maxLength={500} placeholder="e.g. How did the late-game scoring compare?"
                onKeyDown={event=>{
                    if (event.key==="Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                        event.preventDefault();
                        if (!disabled) send(question);
                    }
                }}/>
            <div><small>{question.length ? question.length+"/500" : "Shift + Enter for a new line"}</small>
                <button type="submit" disabled={disabled || !question.trim()} className="btn btn-primary btn-sm">Ask <SendHorizontal size={14}/></button>
            </div>
        </div>
        {first && <div className="pivot-prompts">{SUGGESTIONS.map((text) => <button key={text} type="button" disabled={disabled} onClick={() => send(text)} className="chip text-[12px]">{text}</button>)}</div>}
        <p className="mt-2 text-[11.5px] leading-4 text-slate-500">Pivot answers only from this game’s data and cites every number. Answers are read-only; the game’s full report is in the booklet, built automatically.</p>
    </form>;
}

function RecentGames() {
    const { openGame } = useCompanion();
    const { data } = useApi("/overview");
    const [all,setAll] = useState(false);
    const games = data?.recent_games?.filter(game => game.gameid && game.away_points != null && game.home_points != null);
    if (!games?.length) return null;
    return <div className="pivot-games">
        <div className="flex items-center justify-between">
            <span className="eyebrow">Recent results</span>
            {games.length>3 && <button type="button" className="pivot-more" aria-expanded={all} onClick={()=>setAll(!all)}>{all ? "Show fewer" : "Show all"}</button>}
        </div>
        {(all ? games : games.slice(0,3)).map(game => <button type="button" key={game.gameid} onClick={() => openGame(game)}>
            <TeamMark name={game.away_team} src={game.away_logo} size="h-6 w-6"/>
            <span className="min-w-0 flex-1"><b className="block truncate">{game.away_team} at {game.home_team}</b><small>{formatDate(game.date)}</small></span>
            <span className="ml-auto shrink-0 tabular-nums text-slate-400">{game.away_points}–{game.home_points}</span>
            <ArrowUpRight size={16} aria-hidden="true" className="shrink-0 text-accent"/>
        </button>)}
    </div>;
}

function Body({ draft }) {
    const { launch, job, error, pending, status, retry, cancel, ask, clear } = useCompanion();
    const provider = status?.provider;
    if (!launch && !job) return <div className="pivot-welcome mt-3 text-[13.5px] leading-6 text-slate-400">
        <PivotSignal />
        <p>I’m Pivot, your courtside scout. Open a finished game or a film assignment and choose <span className="text-slate-200">Ask Pivot</span>, then ask me anything about that game. I answer from its data, compared with the pregame forecast and each team’s earlier games, and cite every number.</p>
        <RecentGames />
        {status?.unreachable && <p className="mt-3 text-negative">The Courtside API isn’t reachable right now.</p>}
        {provider && !provider.configured && <p className="mt-3 rounded-lg bg-caution/10 p-3 text-[12.5px] text-caution">Pivot is unavailable: {provider.message}</p>}
    </div>;
    const game = job?.game || launch;
    return <div className="mt-3">
        <MatchupColors a={game.away_team} b={game.home_team} className="pivot-game">
            <div><small>{game.date ? formatDate(String(game.date).slice(0, 10)) : ""}</small>
                <strong>{game.away_team} at {game.home_team}</strong>
                {job?.game?.away_points != null && <span>Final {job.game.away_points}–{job.game.home_points}</span>}
            </div>
            <PivotSignal />
        </MatchupColors>
        {job?.question && <p className="mt-2 text-[12.5px] italic text-slate-400">“{job.question}”</p>}
        {error && <p role="alert" className="mt-3 text-[13px] leading-5 text-negative">{error}</p>}
        {!job && !pending && <Ask {...draft} onAsk={ask} disabled={pending} first />}
        {(pending && !job) && <Stages job={null} />}
        {job && !job.terminal && <><Stages job={job} />
            <p className="mt-3 text-[12px] leading-5 text-slate-500">This runs in the background; keep browsing and I’ll stay here.</p>
            {job.status === "queued" && <button type="button" onClick={cancel} className="btn btn-ghost btn-sm -ml-3 mt-1">Cancel</button>}</>}
        {job?.status === "failed" && <div className="mt-4 rounded-lg bg-negative/10 p-3"><p className="text-[13px] leading-5 text-slate-200">{job.error?.message || "Pivot couldn’t answer."}</p>
            <button type="button" onClick={retry} className="btn btn-secondary btn-sm mt-3"><RotateCcw aria-hidden="true" size={14} />Retry</button></div>}
        {job?.status === "cancelled" && <p className="mt-4 text-[13px] text-slate-400">Cancelled. <button type="button" onClick={retry} className="link">Ask again</button></p>}
        {job?.status === "complete" && job.assessment && <div className="mt-4">
            <AiAssessmentCard record={{ ...assessmentRecord(job), evidence: job.evidence || [], analytics: job.analytics }} />
            {job.cost?.usd != null && <p className="mt-2 text-[11.5px] tabular-nums text-slate-500">Cost ${job.cost.usd.toFixed(4)} · {(job.cost.input_tokens || 0).toLocaleString()} input / {(job.cost.output_tokens || 0).toLocaleString()} output tokens</p>}
        </div>}
        {job?.terminal && <Ask {...draft} onAsk={ask} disabled={pending} />}
        {(job?.terminal || launch) && <button type="button" onClick={()=>{draft.setQuestion(""); clear();}} className="btn btn-ghost btn-sm -ml-3 mt-3">Close this game</button>}
    </div>;
}

function readExpanded() {
    try { return localStorage.getItem("pivot-expanded") === "1"; } catch { return false; }
}

export function PivotLauncher() {
    const { open, setOpen, job, pending } = useCompanion();
    const mood = moodFor(job, pending);
    return <PivotButton open={open} mood={mood} onOpen={() => setOpen(!open)}
        label={`Open Pivot, the game question companion${mood === "working" ? " (answer in progress)" : mood === "done" ? " (answer ready)" : ""}`} />;
}

export default function Companion() {
    const { open, setOpen, job, pending, launch } = useCompanion();
    const [pinned,setPinned] = useState(false);
    const [drafts,setDrafts] = useState({});
    const panel = useRef(null);
    const gameId = launch?.gameid ?? job?.game?.gameid;
    const draft = {
        question:drafts[gameId] || "",
        setQuestion:value=>setDrafts(current=>({...current,[gameId]:value})),
    };
    const [expanded, setExpanded] = useState(readExpanded);
    const mood = moodFor(job, pending);
    const toggleExpanded = () => setExpanded((value) => {
        try { localStorage.setItem("pivot-expanded", value ? "0" : "1"); } catch { /* storage blocked: still toggles */ }
        return !value;
    });
    useEffect(() => {
        if (!open) return;
        const previous = document.activeElement;
        const root = panel.current;
        const shell = document.querySelector(".court-shell");
        if (expanded && shell) shell.inert = true;
        (root.querySelector("textarea") || root.querySelector("button"))?.focus({preventScroll:true});
        return () => {
            if (expanded && shell) shell.inert = false;
            if (previous?.isConnected) previous.focus({preventScroll:true});
        };
    }, [open, expanded, gameId]);
    useEffect(() => {
        if (!open || !expanded) return undefined;
        const onKey = (event) => { if (event.key === "Escape") toggleExpanded(); };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [open, expanded]);
    if (!open) return null;
    const frame = expanded
        ? "fixed inset-0 z-50 flex flex-col overflow-hidden bg-surface sm:inset-4 sm:rounded-2xl sm:shadow-2xl sm:ring-1 sm:ring-line-strong"
        : "fixed inset-x-3 bottom-3 z-40 flex max-h-[min(78vh,680px)] flex-col overflow-hidden rounded-2xl bg-surface shadow-2xl ring-1 ring-line-strong sm:inset-x-auto sm:right-4 sm:w-[438px]";
    return <>
        {expanded && <div aria-hidden="true" onClick={toggleExpanded} className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />}
        <aside ref={panel} data-pinned={pinned && !expanded} aria-label="Pivot, ask about a game" aria-modal={expanded || undefined} role={expanded ? "dialog" : undefined} data-mood={mood} className={`companion-panel ${frame}`}>
            <header className="flex items-center gap-3 border-b border-line px-4 py-3">
                <PivotBadge mood={mood} />
                <div className="min-w-0 flex-1"><p className="text-[14px] font-semibold text-slate-100">Pivot</p><p className="text-[11.5px] text-slate-500">Courtside scout · ask about any finished game</p></div>
                {!expanded && <button type="button" aria-label="Dock Pivot" aria-pressed={pinned} title="Dock Pivot beside the page"
                    onClick={()=>setPinned(!pinned)} className="icon-btn pivot-pin"><PanelRight size={15}/></button>}
                <button type="button" onClick={toggleExpanded} aria-label={expanded ? "Exit full screen" : "Expand Pivot to full screen"} title={expanded ? "Exit full screen (Esc)" : "Full screen"} className="icon-btn h-8 w-8">
                    {expanded ? <Minimize2 aria-hidden="true" size={15} /> : <Maximize2 aria-hidden="true" size={15} />}
                </button>
                <button type="button" onClick={() => setOpen(false)} aria-label="Minimize Pivot" className="icon-btn h-8 w-8"><Minus aria-hidden="true" size={16} /></button>
            </header>
            <div className="overflow-y-auto overscroll-contain px-4 pb-4"><div className={expanded ? "mx-auto w-full max-w-[760px] py-2" : ""}><Body draft={draft} /></div></div>
        </aside>
    </>;
}
