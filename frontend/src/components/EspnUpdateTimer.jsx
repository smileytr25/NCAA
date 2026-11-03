import { useEffect, useRef, useState } from "react";
import { getData, invalidateLiveData } from "../services/apiClient";

export default function EspnUpdateTimer() {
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
    const countdown = remaining == null ? null : `${String(Math.floor(remaining / 60)).padStart(2, "0")}:${String(remaining % 60).padStart(2, "0")}`;
    let label = "Connecting…";
    if (unavailable) label = "Status unavailable";
    else if (status?.enabled === false) label = "Polling paused";
    else if (status?.updating) label = "Updating scores…";
    else if (countdown && remaining > 0) label = `${status.succeeded === false ? "Retry in" : "Next update in"} ${countdown}`;
    else if (status) label = "Update due…";
    return <div className="border-t border-white/5"><div className="mx-auto flex min-h-7 max-w-7xl items-center justify-end gap-2 px-5 text-[10px] text-slate-500 sm:px-8"><span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${status?.updating && !unavailable ? "animate-pulse bg-accent" : "bg-slate-500/60"}`} /><span>ESPN</span><span className="font-medium tabular-nums text-slate-400" role="timer" aria-label={`ESPN: ${label}`}>{label}</span></div></div>;
}
