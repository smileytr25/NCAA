import { useState } from "react";
import { Pencil, Trash2 } from "lucide-react";
import { modelName } from "../../lib/claudeModels";
import { formatDate } from "../../lib/api";
import AnalyticsView from "./AnalyticsView";
import { MatchupColors } from "../../context/TeamColorsContext";

function Statement({ statement, editing, onEdit, className = "" }) {
    if (!statement) return null;
    return <div className={className}>
        {editing
            ? <textarea value={statement.text} onChange={(event) => onEdit({ ...statement, text: event.target.value })} rows={3} maxLength={2000} className="field min-h-[4.5rem] text-[14px]" />
            : <p className="text-[14px] leading-6 text-slate-300">{statement.text}</p>}
    </div>;
}

function ScoutNotes({ notes, team, editing, onEdit }) {
    const sections = [
        ...(team ? [] : (notes?.game || []).map((section, index) => ({ ...section, owner: "Game", path: { where: "game", index } }))),
        ...(notes?.teams || []).filter((row) => !team || row.team === team)
            .flatMap((row) => (row.sections || []).map((section, index) => ({ ...section, owner: row.team, path: { where: "team", team: row.team, index } }))),
    ];
    if (!sections.length) return <p className="mt-4 text-[13px] leading-5 text-slate-500">Detailed notes are not available for this report.</p>;
    return <div className="mt-4 space-y-4">
        {sections.map((section) => {
            const march = section.key === "march";
            return <div key={`${section.owner}-${section.key}`} className={march ? "rounded-lg bg-accent/10 p-3 ring-1 ring-accent/30" : ""}>
                <p className={`text-[12px] font-semibold uppercase tracking-[0.06em] ${march ? "text-accent" : "text-slate-400"}`}>{team ? section.title : `${section.owner} · ${section.title}`}</p>
                <div className="mt-1.5 space-y-2">{section.paragraphs.map((paragraph, index) => <Statement key={index} statement={paragraph}
                    editing={editing} onEdit={(statement) => onEdit(section.path, index, statement)} />)}</div>
            </div>;
        })}
    </div>;
}

// Replace one note paragraph inside scout_notes, by its section's path.
function editNote(notes, path, index, statement) {
    const replace = (section) => ({ ...section, paragraphs: section.paragraphs.map((item, at) => at === index ? statement : item) });
    if (path.where === "game") return { ...notes, game: notes.game.map((section, at) => at === path.index ? replace(section) : section) };
    return { ...notes, teams: notes.teams.map((row) => row.team !== path.team ? row
        : { ...row, sections: row.sections.map((section, at) => at === path.index ? replace(section) : section) }) };
}

// Reports written before Pivot became notes-only keep their original Game flow, read-only.
function EarlierStory({ value, team }) {
    const teams = (value.team_assessments || []).filter((row) => !team || row.team === team);
    return <>
        {!team && value.story?.map((section) => <div key={section.key || section.title} className="mt-4">
            <h5 className="text-[12px] font-semibold uppercase tracking-[0.06em] text-slate-400">{section.title}</h5>
            <div className="mt-1.5 space-y-2">{section.paragraphs.map((paragraph, index) => <Statement key={index} statement={paragraph} />)}</div>
        </div>)}
        {teams.map((row) => <div key={row.team} className="mt-4"><p className="text-[12px] font-medium text-slate-500">{row.team}</p>
            <ul className="mt-1 space-y-2">{row.observations.map((item, index) => <li key={index}><Statement statement={item} /></li>)}</ul></div>)}
    </>;
}

/**
 * Renders a Pivot report: Scout notes (plus Analytics). `team` limits the notes to one team (Team notes).
 * Editing touches only this generated record, never the user's own notes.
 */
export default function AiAssessmentCard({ record, team, onChange, onRemove }) {
    const [draft, setDraft] = useState(null);
    const [view, setView] = useState("notes");
    if (!record) return null;
    const value = draft || record;
    const editing = Boolean(draft);
    const hasNotes = Boolean(value.scout_notes?.teams?.some((row) => (!team || row.team === team) && row.sections?.length) || (!team && value.scout_notes?.game?.length));
    const hasAnalytics = !editing && !team && Boolean(record.analytics?.metrics?.length);
    // Reports saved before Pivot moved to Claude stay readable with their original attribution.
    const legacy = record.generator === "rules";
    const deep = record.mode === "deep";
    const kind = legacy ? "Earlier Courtside report" : deep ? "AI deep dive" : "AI-generated assessment";
    return <section aria-label={kind} className="rounded-xl bg-raised/60 p-4 ring-1 ring-line">
        {editing
            ? <input value={value.headline} onChange={(event) => setDraft({ ...value, headline: event.target.value })} maxLength={200} aria-label="Assessment headline" className="field mt-3 text-[15px] font-semibold" />
            : <h4 className="text-[15px] font-semibold leading-6 text-slate-100">{value.headline}</h4>}
        <Statement statement={value.summary} editing={editing} onEdit={(summary) => setDraft({ ...value, summary })} className="mt-2" />
        {hasAnalytics && <div role="tablist" aria-label="Assessment views" className="mt-4 flex gap-1 rounded-lg bg-canvas/70 p-1">
            {[["notes", "Scout notes"], ["analytics", "Analytics"]].map(([key, label]) => <button key={key} type="button" role="tab" aria-selected={view === key} onClick={() => setView(key)} className={`flex-1 rounded-md px-2 py-1.5 text-[12px] font-medium ${view === key ? "bg-raised text-slate-100 shadow-sm" : "text-slate-500 hover:text-slate-300"}`}>{label}</button>)}
        </div>}
        {view === "analytics" && hasAnalytics ? <MatchupColors a={record.analytics?.teams?.away} b={record.analytics?.teams?.home}><AnalyticsView store={record.analytics} /></MatchupColors> : <>
        {!team && value.pregame_vs_result && <div className="mt-4"><p className="text-[12px] font-medium text-slate-500">Forecast vs result</p>
            <Statement statement={value.pregame_vs_result} editing={editing} onEdit={(pregame_vs_result) => setDraft({ ...value, pregame_vs_result })} className="mt-1" /></div>}
        {hasNotes
            ? <ScoutNotes notes={value.scout_notes} team={team} editing={editing}
                onEdit={(path, index, statement) => setDraft({ ...value, scout_notes: editNote(value.scout_notes, path, index, statement) })} />
            : <EarlierStory value={value} team={team} />}
        </>}
        <p className="mt-3 text-[11.5px] leading-5 text-slate-500">{legacy ? `Written by Courtside’s earlier report engine (${record.engine_version || record.model})` : `Written by ${modelName(record.model)}`}{record.generated_at ? ` on ${formatDate(String(record.generated_at).slice(0, 10))}` : ""} from Courtside data. Check claims against the cited sources and the game itself.</p>
        {(onChange || onRemove) && <div className="mt-2 flex flex-wrap gap-1.5">
            {onChange && !editing && <button type="button" onClick={() => setDraft(record)} className="btn btn-ghost btn-sm -ml-3"><Pencil aria-hidden="true" size={14} />Edit</button>}
            {editing && <><button type="button" onClick={() => { onChange({ ...draft, edited: true, edited_at: new Date().toISOString() }); setDraft(null); }} className="btn btn-secondary btn-sm">Save edits</button>
                <button type="button" onClick={() => setDraft(null)} className="btn btn-ghost btn-sm">Cancel</button></>}
            {onRemove && !editing && <button type="button" onClick={() => { if (window.confirm(`Remove this ${legacy ? "report" : "AI-generated assessment"} from your notebook? Your own notes stay.`)) onRemove(); }} className="btn btn-danger-ghost btn-sm"><Trash2 aria-hidden="true" size={14} />Remove</button>}
        </div>}
    </section>;
}
