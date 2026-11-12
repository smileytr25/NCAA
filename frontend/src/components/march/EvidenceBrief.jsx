import Disclosure from "../ui/Disclosure";

export default function EvidenceBrief({ brief, showResults = true, limit = 3, scrollable = false }) {
    if (!brief) return null;
    const notes = (brief.observations || []).filter((note) => showResults || !note.result_sensitive);
    const renderNote = (note, sources = false) => <li key={note.id} className="relative pl-4 text-[14px] leading-6 text-slate-300 before:absolute before:left-0 before:top-[0.6rem] before:h-1.5 before:w-1.5 before:rounded-full before:bg-accent/70">
        <p>{note.text}</p>
        {sources && <><p className="mt-1 text-[12px] leading-5 text-slate-500">{note.source}</p>{note.baseline?.map((value) => <p key={value} className="mt-0.5 text-[12px] leading-5 text-slate-500">Earlier sample · {value}</p>)}</>}
    </li>;
    return <div tabIndex={scrollable ? 0 : undefined} role={scrollable ? "region" : undefined} aria-label={scrollable ? "Scouting numbers and sources" : undefined} className={scrollable ? "min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain pr-2 [scrollbar-gutter:stable]" : "min-w-0"}>
        <p className="text-[15px] leading-6 text-slate-100">{brief.summary}</p>
        {notes.length > 0 && <ul className="mt-4 space-y-2.5">{notes.slice(0, limit).map((note) => renderNote(note))}</ul>}
        {notes.length > 0 && <Disclosure summary={notes.length > limit ? `More numbers & sources (${notes.length - limit} more)` : "Sources & sample details"} className="mt-4 [&>summary]:text-[13px]" contentClassName="mt-3"><ul className="space-y-3">{notes.map((note) => renderNote(note, true))}</ul></Disclosure>}
        <p className="mt-4 text-[12px] leading-5 text-slate-500">{brief.coverage}</p>
    </div>;
}
