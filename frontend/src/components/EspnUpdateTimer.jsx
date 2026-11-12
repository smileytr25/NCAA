import { useEffect, useRef, useState } from "react";
import { getData, invalidateLiveData } from "../services/apiClient";

/** Live score sync status: a dot and a short countdown, sized for the header. */
export default function EspnUpdateTimer({ className = "" }) {
    const [status, setStatus] = useState(null);
    const [now, setNow] = useState(() => performance.now());
    const [unavailable, setUnavailable] = useState(false);
    const previousCompletion = useRef(undefined);
    useEffect(() => {
        let active = true;
        const synchronize = async () => {
            try {
                const data = await getData("/espn/status");
                if (!active) return;
                setStatus({ ...data, receivedAt: performance.now() });
                setUnavailable(false);
                if (data.succeeded && data.last_completed_at && previousCompletion.current !== undefined && data.last_completed_at !== previousCompletion.current) {
                    invalidateLiveData();
                    window.dispatchEvent(new CustomEvent("espn-scores-updated", { detail: data.last_completed_at }));
                }
                previousCompletion.current = data.last_completed_at;
            } catch { if (active) setUnavailable(true); }
        };
        synchronize();
        const sync = window.setInterval(synchronize, 5000);
        const tick = window.setInterval(() => setNow(performance.now()), 1000);
        window.addEventListener("focus", synchronize);
        return () => { active = false; window.clearInterval(sync); window.clearInterval(tick); window.removeEventListener("focus", synchronize); };
    }, []);
    const remaining = status?.next_update_at ? Math.max(0, Math.ceil((Date.parse(status.next_update_at) - Date.parse(status.server_time) - Math.max(0, now - status.receivedAt)) / 1000)) : null;
    const countdown = remaining == null ? null : `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}`;
    let label = "Connecting…";
    if (unavailable) label = "Unavailable";
    else if (status?.enabled === false) label = "Paused";
    else if (status?.updating) label = "Updating…";
    else if (countdown && remaining > 0) label = `${status.succeeded === false ? "Retry in" : "Next in"} ${countdown}`;
    else if (status) label = "Update due";
    const updating = status?.updating && !unavailable;
    const healthy = status && !unavailable && status.enabled !== false && status.succeeded !== false;
    const dot = updating ? "bg-accent animate-pulse" : healthy ? "bg-positive" : "bg-slate-600";
    return <div className={`flex items-center gap-2 text-[13px] text-slate-500 ${className}`} title="Live scores sync with ESPN on a schedule">
        <span aria-hidden="true" className={`h-1.5 w-1.5 shrink-0 rounded-full transition-colors ${dot}`} />
        <span className="hidden xl:inline">Scores</span>
        <span className="font-medium tabular-nums text-slate-400" role="timer" aria-label={`ESPN scores: ${label}`}>{label}</span>
    </div>;
}
