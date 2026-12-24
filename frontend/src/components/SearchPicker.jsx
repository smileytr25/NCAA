import { useId, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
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
        <label className="field-label" htmlFor={listId}>{label}</label>
        <div className={`field flex h-11 items-center gap-2.5 px-3 ${open ? "shadow-[inset_0_0_0_1px_var(--color-accent),0_0_0_3px_color-mix(in_srgb,var(--color-accent)_22%,transparent)]" : ""}`}>
            {showLogo && selected?.logo && !open && <TeamMark name={selected.label} src={selected.logo} size="h-6 w-6" />}
            <input id={listId} type="text" autoComplete="off" role="combobox" aria-autocomplete="list" aria-expanded={open} aria-controls={`${listId}-results`} aria-activedescendant={open && filtered[active] ? `${listId}-option-${active}` : undefined}
                value={open ? query : selected?.label || ""} placeholder={open && selected ? selected.label : placeholder}
                onFocus={() => { setQuery(""); setActive(0); setOpen(true); }}
                onChange={(event) => { setQuery(event.target.value); setActive(0); setOpen(true); }}
                onKeyDown={(event) => {
                    if (event.key === "Escape") setOpen(false);
                    if (event.key === "ArrowDown") { event.preventDefault(); setOpen(true); setActive((index) => Math.max(0, Math.min(index + 1, filtered.length - 1))); }
                    if (event.key === "ArrowUp") { event.preventDefault(); setActive((index) => Math.max(0, index - 1)); }
                    if (event.key === "Enter" && open && filtered[active]) { event.preventDefault(); choose(filtered[active]); }
                }}
                className="h-full min-w-0 w-full bg-transparent text-[15px] font-medium text-slate-100 outline-none placeholder:font-normal placeholder:text-slate-500" />
            <ChevronDown aria-hidden="true" size={16} strokeWidth={2} className={`shrink-0 text-slate-500 transition-transform duration-200 ${open ? "rotate-180" : ""}`} />
        </div>
        {open && <div id={`${listId}-results`} role="listbox"
            // Keep focus in the input while choosing: Safari and the Mac app don't focus a clicked button, so the
            // input's blur would close the list before the click landed (only Enter worked).
            onMouseDown={(event) => event.preventDefault()} className="popover inset-x-0 top-[calc(100%+6px)] max-h-80 overflow-y-auto" style={{ "--origin": "top center" }}>
            {filtered.length ? filtered.map((option, index) => <button id={`${listId}-option-${index}`} role="option" aria-selected={option.value === value} key={option.value} type="button" onMouseEnter={() => setActive(index)} onClick={() => choose(option)} data-highlighted={index === active} className="menu-item min-h-11 py-1.5">
                {showLogo && <TeamMark name={option.label} src={option.logo} size="h-7 w-7" />}
                <span className="min-w-0 flex-1"><span className="block truncate text-[14px] font-medium">{option.label}</span>{option.subtitle && <span className="block truncate text-[12px] text-slate-500">{option.subtitle}</span>}</span>
                {option.value === value && <Check aria-hidden="true" size={16} strokeWidth={2.4} className="shrink-0 text-accent" />}
            </button>) : <p className="px-3 py-4 text-[14px] text-slate-400">No matches</p>}
        </div>}
    </div>;
}
