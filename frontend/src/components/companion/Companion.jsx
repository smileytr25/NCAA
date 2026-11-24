import { useEffect, useState } from "react";
import { BookmarkPlus, Check, Circle, LoaderCircle, Maximize2, Minimize2, Minus, RotateCcw, Telescope } from "lucide-react";
import { useCompanion } from "../../context/CompanionContext";
import { assessmentRecord, notebookAssessment, saveAssessmentToNotebook } from "../../lib/marchNotebook";
import { formatDate } from "../../lib/api";
import AiAssessmentCard from "./AiAssessmentCard";
import { modelName } from "../../lib/claudeModels";
import PivotButton, { PivotBadge } from "./PivotButton";

const STEPS = [["queued", "Queued"], ["building_context", "Gathering game evidence"], ["generating", "Writing the assessment"], ["validating", "Checking every citation"]];

function moodFor(job, pending) {
    if (pending || (job && !job.terminal)) return "working";
    if (job?.status === "complete") return "done";
    if (job?.status === "failed") return "concerned";
    return "idle";
}

function Stages({ job }) {
    const current = STEPS.findIndex(([key]) => key === (job?.stage || "queued"));
    return <ol className="mt-4 space-y-2" aria-label="Assessment progress">{STEPS.map(([key, label], index) => {
        const done = index < current, active = index === current;
        return <li key={key} className={`flex items-center gap-2.5 text-[13px] ${active ? "text-slate-100" : done ? "text-slate-400" : "text-slate-600"}`} aria-current={active ? "step" : undefined}>
            {done ? <Check aria-hidden="true" size={15} className="text-positive" /> : active ? <LoaderCircle aria-hidden="true" size={15} className="animate-spin text-accent" /> : <Circle aria-hidden="true" size={15} />}{label}
        </li>;
    })}</ol>;
}

function NotebookAction({ job, launch }) {
    const game = launch || job.game;
    const season = job.game.season;
    const [state, setState] = useState(() => notebookAssessment(season, game)?.job_id === job.job_id ? "saved" : "");
    const [message, setMessage] = useState("");
    const existing = notebookAssessment(season, game);
    const add = () => {
        if (existing?.edited && existing.job_id !== job.job_id && !window.confirm("Replace the AI assessment you edited for this game? Your own notes are not affected.")) return;
        const result = saveAssessmentToNotebook(season, game, assessmentRecord(job));
        setState(result.ok ? "saved" : "error");
        setMessage(result.ok ? "Added to this game’s March Lab notebook entry. Your notes were left as they were." : result.error);
    };
    return <div className="mt-4">
        <button type="button" onClick={add} disabled={state === "saved"} className="btn btn-primary btn-sm w-full justify-center">
            {state === "saved" ? <><Check aria-hidden="true" size={15} />In your notebook</> : <><BookmarkPlus aria-hidden="true" size={15} />{existing ? "Replace notebook assessment" : "Add to notebook"}</>}
        </button>
        {message && <p role="status" className={`mt-2 text-[12px] leading-5 ${state === "error" ? "text-negative" : "text-slate-400"}`}>{message}</p>}
        {state === "saved" && <p className="mt-1 text-[12px] leading-5 text-slate-500">Mark the game studied in March Lab to see it in Team notes.</p>}
    </div>;
}

function FollowUp({ onAsk, disabled }) {
    const [question, setQuestion] = useState("");
    return <form className="mt-4 border-t border-line pt-4" onSubmit={(event) => { event.preventDefault(); if (question.trim()) { onAsk(question.trim()); setQuestion(""); } }}>
        <label htmlFor="pivot-question" className="text-[12px] font-medium text-slate-400">Ask Pivot about this game</label>
        <div className="mt-1.5 flex gap-2"><input id="pivot-question" value={question} onChange={(event) => setQuestion(event.target.value)} maxLength={500} placeholder="e.g. How did the late-game scoring compare?" className="field min-w-0 flex-1 text-[13px]" />
            <button type="submit" disabled={disabled || !question.trim()} className="btn btn-secondary btn-sm">Ask</button></div>
        <p className="mt-1 text-[11.5px] text-slate-500">Starts a new assessment answered only from this game’s evidence.</p>
    </form>;
}

function Body() {
    const { launch, job, error, pending, status, retry, cancel, ask, clear, deepDive } = useCompanion();
    const provider = status?.provider;
    if (!launch && !job) return <div className="mt-3 text-[13.5px] leading-6 text-slate-400">
        <p>I’m Pivot, your courtside scout. Open a finished game or a Film Room card and choose <span className="text-slate-200">Assess with Pivot</span>. I’ll compare the result with the pregame forecast and each team’s earlier averages, citing every number.</p>
        {status?.unreachable && <p className="mt-3 text-negative">The Courtside API isn’t reachable right now.</p>}
        {provider && !provider.configured && <p className="mt-3 rounded-lg bg-caution/10 p-3 text-[12.5px] text-caution">Assessments are unavailable: {provider.message}</p>}
    </div>;
    const game = job?.game || launch;
    return <div className="mt-3">
        <div className="flex items-baseline justify-between gap-3"><p className="min-w-0 truncate text-[14px] font-semibold text-slate-100">{game.away_team} at {game.home_team}</p><p className="shrink-0 text-[12px] tabular-nums text-slate-500">{game.date ? formatDate(String(game.date).slice(0, 10)) : ""}</p></div>
        {job?.game?.away_points != null && <p className="text-[12px] tabular-nums text-slate-500">Final {job.game.away_points}–{job.game.home_points}</p>}
        {job?.question && <p className="mt-2 text-[12.5px] italic text-slate-400">“{job.question}”</p>}
        {error && <p role="alert" className="mt-3 text-[13px] leading-5 text-negative">{error}</p>}
        {error && !job && <button type="button" onClick={retry} className="btn btn-secondary btn-sm mt-3"><RotateCcw aria-hidden="true" size={14} />Try again</button>}
        {(pending && !job) && <Stages job={null} />}
        {job && !job.terminal && <><Stages job={job} />
            <p className="mt-3 text-[12px] leading-5 text-slate-500">This runs in the background; keep browsing and I’ll stay here. Progress isn’t measured in percent because the model doesn’t report it.</p>
            {job.status === "queued" && <button type="button" onClick={cancel} className="btn btn-ghost btn-sm -ml-3 mt-1">Cancel</button>}</>}
        {job?.status === "failed" && <div className="mt-4 rounded-lg bg-negative/10 p-3"><p className="text-[13px] leading-5 text-slate-200">{job.error?.message || "The assessment failed."}</p>
            <button type="button" onClick={retry} className="btn btn-secondary btn-sm mt-3"><RotateCcw aria-hidden="true" size={14} />Retry</button></div>}
        {job?.status === "cancelled" && <p className="mt-4 text-[13px] text-slate-400">Cancelled. <button type="button" onClick={retry} className="link">Start again</button></p>}
        {job?.status === "complete" && job.assessment && <div className="mt-4">
            <AiAssessmentCard record={{ ...assessmentRecord(job), evidence: job.evidence || [], analytics: job.analytics }} />
            {job.cost?.usd != null && <p className="mt-2 text-[11.5px] tabular-nums text-slate-500">Cost ${job.cost.usd.toFixed(4)} · {(job.cost.input_tokens || 0).toLocaleString()} input / {(job.cost.output_tokens || 0).toLocaleString()} output tokens</p>}
            {job.mode !== "deep" && !job.question && <button type="button" onClick={deepDive} disabled={pending} className="btn btn-secondary btn-sm mt-3 w-full justify-center"><Telescope aria-hidden="true" size={15} />Deep dive with {modelName(status?.deep_model || "claude-sonnet-5-5")}</button>}
            <NotebookAction key={job.job_id} job={job} launch={launch} />
            <FollowUp onAsk={ask} disabled={pending} />
        </div>}
        {job?.terminal && <button type="button" onClick={clear} className="btn btn-ghost btn-sm -ml-3 mt-3">Clear</button>}
    </div>;
}

function readExpanded() {
    try { return localStorage.getItem("pivot-expanded") === "1"; } catch { return false; }
}

export default function Companion() {
    const { open, setOpen, job, pending } = useCompanion();
    const [expanded, setExpanded] = useState(readExpanded);
    const mood = moodFor(job, pending);
    const toggleExpanded = () => setExpanded((value) => {
        try { localStorage.setItem("pivot-expanded", value ? "0" : "1"); } catch { /* storage blocked: still toggles */ }
        return !value;
    });
    useEffect(() => {
        if (!open || !expanded) return undefined;
        const onKey = (event) => { if (event.key === "Escape") toggleExpanded(); };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [open, expanded]);
    if (!open) return <PivotButton mood={mood} onOpen={() => setOpen(true)}
        label={`Open Pivot, the game assessment companion${mood === "working" ? " (assessment in progress)" : mood === "done" ? " (assessment ready)" : ""}`} />;
    const frame = expanded
        ? "fixed inset-0 z-50 flex flex-col overflow-hidden bg-surface sm:inset-4 sm:rounded-2xl sm:shadow-2xl sm:ring-1 sm:ring-line-strong"
        : "fixed inset-x-3 bottom-3 z-40 flex max-h-[min(78vh,680px)] flex-col overflow-hidden rounded-2xl bg-surface shadow-2xl ring-1 ring-line-strong sm:inset-x-auto sm:right-4 sm:w-[400px]";
    return <>
        {expanded && <div aria-hidden="true" onClick={toggleExpanded} className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />}
        <aside aria-label="Pivot game assessment companion" aria-modal={expanded || undefined} role={expanded ? "dialog" : undefined} className={`companion-panel ${frame}`}>
            <header className="flex items-center gap-3 border-b border-line px-4 py-3">
                <PivotBadge mood={mood} />
                <div className="min-w-0 flex-1"><p className="text-[14px] font-semibold text-slate-100">Pivot</p><p className="text-[11.5px] text-slate-500">Courtside scout · AI assessments</p></div>
                <button type="button" onClick={toggleExpanded} aria-label={expanded ? "Exit full screen" : "Expand Pivot to full screen"} title={expanded ? "Exit full screen (Esc)" : "Full screen"} className="icon-btn h-8 w-8">
                    {expanded ? <Minimize2 aria-hidden="true" size={15} /> : <Maximize2 aria-hidden="true" size={15} />}
                </button>
                <button type="button" onClick={() => setOpen(false)} aria-label="Minimize Pivot" className="icon-btn h-8 w-8"><Minus aria-hidden="true" size={16} /></button>
            </header>
            <div className="overflow-y-auto overscroll-contain px-4 pb-4"><div className={expanded ? "mx-auto w-full max-w-[760px] py-2" : ""}><Body /></div></div>
        </aside>
    </>;
}
