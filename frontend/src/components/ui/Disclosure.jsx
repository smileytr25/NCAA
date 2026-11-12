import { ChevronRight } from "lucide-react";

/** A quiet expandable section for methodology, sources, and other detail. */
export default function Disclosure({ summary, children, className = "", contentClassName = "prose-note mt-4", open }) {
    return <details className={`disclosure ${className}`} open={open}>
        <summary><ChevronRight aria-hidden="true" size={16} strokeWidth={2} className="disclosure-chevron" />{summary}</summary>
        <div className={contentClassName}>{children}</div>
    </details>;
}
