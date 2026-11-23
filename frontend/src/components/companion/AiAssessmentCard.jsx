import { useState } from "react";
import { BadgeCheck, History, ListChecks, Pencil, Sparkles, Trash2, TriangleAlert } from "lucide-react";
import { formatDate } from "../../lib/api";

export function ProvenanceBadge({ provenance }) {
    const kind = provenance?.kind;
    if (kind === "verified_archive") return <span className="tag inline-flex items-center gap-1 !text-positive"><BadgeCheck aria-hidden="true" size={13} />Verified pregame forecast</span>;
    if (kind === "reconstructed") return <span className="tag inline-flex items-center gap-1 !text-caution" title="Recomputed later from data dated before the game. Not captured before tipoff."><History aria-hidden="true" size={13} />Reconstructed forecast · not captured pregame</span>;
    return <span className="tag inline-flex items-center gap-1"><TriangleAlert aria-hidden="true" size={13} />No pregame forecast</span>;
}

function Citations({ ids, evidence, openId, setOpenId }) {
    if (!ids?.length) return null;
    return <span className="ml-1 inline-flex flex-wrap gap-1 align-middle">{ids.map((id) => {
        const known = evidence.some((item) => item.id === id);
        return <button key={id} type="button" disabled={!known} onClick={() => setOpenId(openId === id ? null : id)}
            aria-expanded={openId === id} title={known ? "Show source" : "Source not saved"}
            className="rounded px-1.5 py-px font-mono text-[10.5px] leading-4 text-slate-400 ring-1 ring-line hover:text-accent aria-expanded:text-accent">{id}</button>;
    })}</span>;
}

function EvidenceDetail({ id, evidence }) {
    const item = evidence.find((entry) => entry.id === id);
    if (!item) return null;
    return <div className="mt-2 rounded-lg bg-canvas/70 p-3 text-[12px] leading-5 ring-1 ring-line">
        <p className="font-medium text-slate-200">{item.label}</p>
        <p className="mt-0.5 text-slate-300">{String(item.value)}</p>
        <p className="mt-1 text-slate-500">{item.source}{item.source_date ? ` · ${String(item.source_date).slice(0, 10)}` : ""}{item.sample_size != null ? ` · sample ${item.sample_size}` : ""}</p>
    </div>;
}

function Statement({ statement, evidence, editing, onEdit, className = "" }) {
    const [openId, setOpenId] = useState(null);
    if (!statement) return null;
    return <div className={className}>
        {editing
            ? <textarea value={statement.text} onChange={(event) => onEdit({ ...statement, text: event.target.value })} rows={3} maxLength={2000} className="field min-h-[4.5rem] text-[14px]" />
            : <p className="text-[14px] leading-6 text-slate-300">{statement.text}<Citations ids={statement.evidence_ids} evidence={evidence} openId={openId} setOpenId={setOpenId} /></p>}
        {openId && <EvidenceDetail id={openId} evidence={evidence} />}
    </div>;
}

function ScoutNotes({ notes, evidence, team }) {
    const sections = [
        ...(team ? [] : (notes?.game || []).map((section) => ({ ...section, team: "Game" }))),
        ...(notes?.teams || []).filter((row) => !team || row.team === team)
            .flatMap((row) => (row.sections || []).map((section) => ({ ...section, team: row.team }))),
    ];
    if (!sections.length) return <p className="mt-4 text-[13px] leading-5 text-slate-500">Detailed notes are not available for this report.</p>;
    return <div className="mt-4 space-y-4">
        {sections.map((section) => {
            const march = section.key === "march";
            return <div key={`${section.team}-${section.key}`} className={march ? "rounded-lg bg-accent/10 p-3 ring-1 ring-accent/30" : ""}>
                <p className={`text-[12px] font-semibold uppercase tracking-[0.06em] ${march ? "text-accent" : "text-slate-400"}`}>{team ? section.title : `${section.team} · ${section.title}`}</p>
                <div className="mt-1.5 space-y-2">{section.paragraphs.map((paragraph, index) => <Statement key={index} statement={paragraph} evidence={evidence} />)}</div>
            </div>;
        })}
    </div>;
}

/**
 * Renders an AI assessment. `team` limits observations to one team (Team notes).
 * Editing touches only this generated record, never the user's own notes.
 */
export default function AiAssessmentCard({ record, team, onChange, onRemove, compact = false }) {
    const [draft, setDraft] = useState(null);
    const [view, setView] = useState(team ? "notes" : "flow");
    if (!record) return null;
    const value = draft || record;
    const evidence = record.evidence || [];
    const editing = Boolean(draft);
    const teams = (value.team_assessments || []).filter((row) => !team || row.team === team);
    const hasScoutNotes = !compact && !editing && Boolean(value.scout_notes?.teams?.some((row) => (!team || row.team === team) && row.sections?.length) || (!team && value.scout_notes?.game?.length));
    const editTeam = (name, index, statement) => setDraft({ ...value, team_assessments: value.team_assessments.map((row) => row.team !== name ? row
        : { ...row, observations: row.observations.map((item, position) => position === index ? statement : item) }) });
    const rules = record.generator === "rules";
    const kind = rules ? "Rule-based report" : "AI-generated assessment";
    return <section aria-label={kind} className="rounded-xl bg-raised/60 p-4 ring-1 ring-line">
        <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-[0.06em] text-accent">{rules ? <ListChecks aria-hidden="true" size={13} /> : <Sparkles aria-hidden="true" size={13} />}{kind}</span>
            <ProvenanceBadge provenance={record.provenance} />
            {record.edited && <span className="tag">Edited by you</span>}
        </div>
        {editing
            ? <input value={value.headline} onChange={(event) => setDraft({ ...value, headline: event.target.value })} maxLength={200} aria-label="Assessment headline" className="field mt-3 text-[15px] font-semibold" />
            : <h4 className="mt-2 text-[15px] font-semibold leading-6 text-slate-100">{value.headline}</h4>}
        <Statement statement={value.summary} evidence={evidence} editing={editing} onEdit={(summary) => setDraft({ ...value, summary })} className="mt-2" />
        {hasScoutNotes && <div role="tablist" aria-label="Assessment views" className="mt-4 flex gap-1 rounded-lg bg-canvas/70 p-1">
            <button type="button" role="tab" aria-selected={view === "flow"} onClick={() => setView("flow")} className={`flex-1 rounded-md px-2 py-1.5 text-[12px] font-medium ${view === "flow" ? "bg-raised text-slate-100 shadow-sm" : "text-slate-500 hover:text-slate-300"}`}>Game flow</button>
            <button type="button" role="tab" aria-selected={view === "notes"} onClick={() => setView("notes")} className={`flex-1 rounded-md px-2 py-1.5 text-[12px] font-medium ${view === "notes" ? "bg-raised text-slate-100 shadow-sm" : "text-slate-500 hover:text-slate-300"}`}>Scout notes</button>
        </div>}
        {view === "notes" && hasScoutNotes ? <ScoutNotes notes={value.scout_notes} evidence={evidence} team={team} /> : <>
        {!compact && value.pregame_vs_result && !(value.story?.length > 0 && !team) && <div className="mt-4"><p className="text-[12px] font-medium text-slate-500">Pregame forecast vs result</p>
            <Statement statement={value.pregame_vs_result} evidence={evidence} editing={editing} onEdit={(pregame_vs_result) => setDraft({ ...value, pregame_vs_result })} className="mt-1" /></div>}
        {value.story?.length > 0 && !team && <div className="mt-4 space-y-4">{value.story.map((section, sectionIndex) => <div key={section.key || section.title}>
            <h5 className="text-[12px] font-semibold uppercase tracking-[0.06em] text-slate-400">{section.title}</h5>
            <div className="mt-1.5 space-y-2">{section.paragraphs.map((paragraph, index) => <Statement key={index} statement={paragraph} evidence={evidence} editing={editing}
                onEdit={(statement) => setDraft({ ...value, story: value.story.map((item, position) => position !== sectionIndex ? item
                    : { ...item, paragraphs: item.paragraphs.map((entry, at) => at === index ? statement : entry) }) })} />)}</div>
        </div>)}</div>}
        {value.story?.length > 0 && team && <details className="disclosure mt-4"><summary className="text-[12px]">Full game story</summary>
            <div className="mt-2 space-y-3">{value.story.map((section) => <div key={section.key || section.title}><p className="text-[11.5px] font-semibold uppercase tracking-[0.06em] text-slate-500">{section.title}</p>
                {section.paragraphs.map((paragraph, index) => <Statement key={index} statement={paragraph} evidence={evidence} className="mt-1" />)}</div>)}</div></details>}
        {value.story?.length > 0 && !team && teams.length > 0 && <details className="disclosure mt-4"><summary className="text-[12px]">Team-by-team notes</summary>
            {teams.map((row) => <div key={row.team} className="mt-3"><p className="text-[12px] font-medium text-slate-500">{row.team}</p>
                <ul className="mt-1 space-y-2">{row.observations.map((item, index) => <li key={index}><Statement statement={item} evidence={evidence} editing={editing} onEdit={(statement) => editTeam(row.team, index, statement)} /></li>)}</ul></div>)}</details>}
        {!(value.story?.length > 0 && !team) && teams.map((row) => <div key={row.team} className="mt-4">
            <p className="text-[12px] font-medium text-slate-500">{row.team}</p>
            <ul className="mt-1 space-y-2">{row.observations.map((item, index) => <li key={index}><Statement statement={item} evidence={evidence} editing={editing} onEdit={(statement) => editTeam(row.team, index, statement)} /></li>)}</ul>
        </div>)}
        {!compact && value.film_questions?.length > 0 && <div className="mt-4"><p className="text-[12px] font-medium text-slate-500">Check on film</p>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-[13px] leading-5 text-slate-400">{value.film_questions.map((item) => <li key={item}>{item}</li>)}</ul></div>}
        {value.limitations?.length > 0 && <details className="disclosure mt-4"><summary className="text-[12px]">Limitations ({value.limitations.length})</summary>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-[12px] leading-5 text-slate-500">{value.limitations.map((item) => <li key={item}>{item}</li>)}</ul></details>}
        </>}
        <p className="mt-3 text-[11.5px] leading-5 text-slate-500">{rules ? `Written by Courtside’s rule engine (${record.engine_version || record.model})` : `Generated by ${record.model || "an AI model"}`}{record.generated_at ? ` on ${formatDate(String(record.generated_at).slice(0, 10))}` : ""} from Courtside data. Check claims against the cited sources and the game itself.</p>
        {(onChange || onRemove) && <div className="mt-2 flex flex-wrap gap-1.5">
            {onChange && !editing && <button type="button" onClick={() => setDraft(record)} className="btn btn-ghost btn-sm -ml-3"><Pencil aria-hidden="true" size={14} />Edit</button>}
            {editing && <><button type="button" onClick={() => { onChange({ ...draft, edited: true, edited_at: new Date().toISOString() }); setDraft(null); }} className="btn btn-secondary btn-sm">Save edits</button>
                <button type="button" onClick={() => setDraft(null)} className="btn btn-ghost btn-sm">Cancel</button></>}
            {onRemove && !editing && <button type="button" onClick={() => { if (window.confirm(`Remove this ${rules ? "rule-based report" : "AI-generated assessment"} from your notebook? Your own notes stay.`)) onRemove(); }} className="btn btn-danger-ghost btn-sm"><Trash2 aria-hidden="true" size={14} />Remove</button>}
        </div>}
    </section>;
}
