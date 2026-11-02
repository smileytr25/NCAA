import { useId, useRef, useState } from "react";
import { TeamMark } from "./ui";

export default function SearchPicker({ label, value, options = [], onSelect, placeholder = "Search…", showLogo = false }) {
    const [query, setQuery] = useState("");
    const [open, setOpen] = useState(false);
    const [active, setActive] = useState(0);
    const wrapper = useRef(null);
    const listId = useId();
    const selected = options.find((option) => option.value === value);
    const filtered = options.filter((option) => `${option.label} ${option.subtitle || ""}`.toLowerCase().includes(query.toLowerCase())).slice(0, 8);

    function choose(option) {
        onSelect(option.value);
        setQuery("");
        setOpen(false);
        setActive(0);
    }

    return <div ref={wrapper} className="relative min-w-0" onBlur={(event) => {
        if (!wrapper.current?.contains(event.relatedTarget)) setOpen(false);
    }}>
        <label className="mb-2 block text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-400" htmlFor={listId}>{label}</label>
        <div className={`flex items-center gap-3 rounded-xl border bg-[#141c2a] px-4 transition ${open ? "border-[#e4ba73] shadow-[0_0_0_3px_rgba(228,186,115,0.09)]" : "border-white/15 hover:border-white/30"}`}>
            {showLogo && selected?.logo && !open && <TeamMark name={selected.label} src={selected.logo} size="h-7 w-7" />}
            <input id={listId} type="text" autoComplete="off" role="combobox" aria-autocomplete="list" aria-expanded={open} aria-controls={`${listId}-results`} aria-activedescendant={open && filtered[active] ? `${listId}-option-${active}` : undefined}
                value={open ? query : selected?.label || ""} placeholder={placeholder}
                onFocus={() => { setQuery(""); setActive(0); setOpen(true); }}
                onChange={(event) => { setQuery(event.target.value); setActive(0); setOpen(true); }}
                onKeyDown={(event) => {
                    if (event.key === "Escape") setOpen(false);
                    if (event.key === "ArrowDown") { event.preventDefault(); setOpen(true); setActive((index) => Math.max(0, Math.min(index + 1, filtered.length - 1))); }
                    if (event.key === "ArrowUp") { event.preventDefault(); setActive((index) => Math.max(0, index - 1)); }
                    if (event.key === "Enter" && open && filtered[active]) { event.preventDefault(); choose(filtered[active]); }
                }}
                className="min-w-0 w-full bg-transparent py-3.5 text-sm font-medium text-white outline-none placeholder:text-slate-600" />
            <span aria-hidden="true" className="text-slate-500">⌕</span>
        </div>
        {open && <div id={`${listId}-results`} role="listbox" className="absolute inset-x-0 top-full z-50 mt-2 max-h-80 overflow-y-auto rounded-xl border border-white/15 bg-[#192233] p-1.5 shadow-[0_22px_55px_rgba(0,0,0,0.55)]">
            {filtered.length ? filtered.map((option, index) => <button id={`${listId}-option-${index}`} role="option" aria-selected={option.value === value} key={option.value} type="button" onMouseEnter={() => setActive(index)} onClick={() => choose(option)} className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left ${index === active ? "bg-white/10" : "hover:bg-white/5"}`}>
                {showLogo && <TeamMark name={option.label} src={option.logo} size="h-7 w-7" />}
                <span className="min-w-0"><span className="block truncate text-sm font-medium text-white">{option.label}</span>{option.subtitle && <span className="block truncate text-xs text-slate-400">{option.subtitle}</span>}</span>
                {option.value === value && <span className="ml-auto text-[#e4ba73]">✓</span>}
            </button>) : <p className="px-3 py-4 text-sm text-slate-400">No matches</p>}
        </div>}
    </div>;
}
