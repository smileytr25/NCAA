import { ChevronDown, Search, X } from "lucide-react";

export function Select({ size = "md", className = "", wrapClassName = "", children, ...props }) {
    return <span className={`select-wrap ${wrapClassName}`}>
        <select {...props} className={`field ${size === "sm" ? "field-sm" : ""} ${className}`}>{children}</select>
        <ChevronDown aria-hidden="true" size={15} strokeWidth={2} />
    </span>;
}

export function SearchField({ value, onChange, size = "md", className = "", inputClassName = "", ...props }) {
    return <span className={`field-icon block ${className}`}>
        <Search aria-hidden="true" size={16} strokeWidth={2} />
        <input type="search" value={value} onChange={(event) => onChange(event.target.value)} autoComplete="off" {...props} className={`field ${size === "sm" ? "field-sm" : ""} pr-9 [&::-webkit-search-cancel-button]:hidden ${inputClassName}`} />
        {value && <button type="button" aria-label="Clear search" onClick={() => onChange("")} className="absolute right-2 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-full bg-white/10 text-slate-300 transition-colors hover:bg-white/20 hover:text-white"><X aria-hidden="true" size={13} strokeWidth={2.4} /></button>}
    </span>;
}
