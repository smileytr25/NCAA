import { useState } from "react";
import PivotMascot from "./PivotMascot";

const SIZE = 68;          // Rendered mascot width in px.

/**
 * Pivot, minimized, sits in the bottom-right corner and opens the assessment
 * companion when clicked.
 */
export default function RoamingPivot({ mood, label, onOpen }) {
    const [shown, setShown] = useState(() => { try { return localStorage.getItem("pivot-shown") === "1"; } catch { return false; } });
    const toggleShown = () => setShown((v) => { const next = !v; try { localStorage.setItem("pivot-shown", next ? "1" : "0"); } catch { /* ignore */ } return next; });
    return <>
    <button type="button" onClick={toggleShown} aria-expanded={shown} aria-label={shown ? "Hide Pivot" : "Show Pivot"}
        className={`pivot-tab ${shown ? "pivot-tab-open" : ""}`}>
        <span aria-hidden="true">{shown ? "›" : "‹"}</span>
    </button>
    <div className="pivot-lane pivot-lane-still" aria-live="off">
        <div className={`pivot-slide ${shown ? "pivot-slide-in" : ""}`} inert={!shown ? "" : undefined} aria-hidden={!shown}>
        <button type="button" onClick={onOpen} aria-label={label} tabIndex={shown ? 0 : -1}
            className="pivot-roamer group relative block rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent" style={{ width: SIZE, height: SIZE * 1.2 }}>
            <PivotMascot mood={mood} size={SIZE} />
            {mood !== "idle" && <span aria-hidden="true" className={`absolute right-1 top-1 h-2.5 w-2.5 rounded-full ring-2 ring-canvas ${mood === "working" ? "animate-pulse bg-accent" : mood === "done" ? "bg-positive" : "bg-negative"}`} />}
            <span className="pointer-events-none absolute bottom-full left-1/2 mb-1 -translate-x-1/2 whitespace-nowrap rounded-md bg-raised px-2 py-1 text-[11.5px] text-slate-200 opacity-0 shadow ring-1 ring-line transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                {mood === "working" ? "Working on it…" : mood === "done" ? "Your report is ready" : mood === "concerned" ? "Something went wrong" : "Ask Pivot about a game"}
            </span>
        </button>
        </div>
    </div>
    </>;
}
