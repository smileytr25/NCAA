import { Check, LoaderCircle, Sparkles, TriangleAlert } from "lucide-react";

const STATES = {
    idle: { label: "Ask Pivot", Icon: Sparkles },
    working: { label: "Working…", Icon: LoaderCircle },
    done: { label: "Report ready", Icon: Check },
    concerned: { label: "Needs attention", Icon: TriangleAlert },
};

/**
 * Pivot's launcher: a pill button with a highlight sweeping around its border.
 * Colors come from the theme accent (and positive/negative for finished states);
 * styles live under .pivot-button in index.css.
 */
export default function PivotButton({ mood = "idle", label, onOpen, open }) {
    const { label: text, Icon } = STATES[mood] || STATES.idle;
    return <button type="button" onClick={onOpen} aria-expanded={open} aria-label={label} data-state={mood in STATES ? mood : "idle"} className="pivot-button">
        <Icon aria-hidden="true" size={16} strokeWidth={2.2} className={mood === "working" ? "animate-spin" : ""} />
        <span>{text}</span>
    </button>;
}

/** Small gradient badge used in the open panel's header. */
export function PivotBadge({ mood = "idle" }) {
    return <span aria-hidden="true" data-state={mood} className="pivot-badge"><Sparkles size={16} strokeWidth={2.2} /></span>;
}
