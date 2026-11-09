export default function EvidenceBrief({ brief, showResults = true, limit = 3, scrollable = false }) {
    if (!brief) return null;
    const notes = (brief.observations || []).filter((note) => showResults || !note.result_sensitive);
    const renderNote = (note, sources = false) => <li key={note.id} className="border-l-2 border-accent/25 pl-3 text-xs leading-6 text-slate-300"><p>{note.text}</p>{sources && <><p className="mt-1 text-[10px] leading-5 text-slate-500">{note.source}</p>{note.baseline?.map((value) => <p key={value} className="mt-1 text-[10px] leading-5 text-slate-500">Earlier sample · {value}</p>)}</>}</li>;
    return <div tabIndex={scrollable ? 0 : undefined} role={scrollable ? "region" : undefined} aria-label={scrollable ? "Scouting numbers and sources" : undefined} className={scrollable ? "min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain pr-2 [scrollbar-gutter:stable] focus-visible:outline-2 focus-visible:outline-accent" : "min-w-0"}>
        <p className="text-sm leading-6 text-slate-200">{brief.summary}</p>
        {notes.length > 0 && <ul className="mt-4 space-y-3">{notes.slice(0, limit).map((note) => renderNote(note))}</ul>}
        {notes.length > 0 && <details className="mt-4"><summary className="cursor-pointer text-[10px] font-semibold text-slate-400 hover:text-accent">{notes.length > limit ? `More numbers & sources (${notes.length - limit} more)` : "Sources & sample details"}</summary><ul className="mt-3 space-y-3">{notes.map((note) => renderNote(note, true))}</ul></details>}
        <p className="mt-4 text-[10px] leading-5 text-slate-500">{brief.coverage}</p>
    </div>;
}
