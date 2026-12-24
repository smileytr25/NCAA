import { useEffect, useState } from "react";
import { formatUpdateTime, scoreSyncHealth } from "../lib/freshness";
import { getData, publishScoreRevision } from "../services/apiClient";
import { snapshot, publish, useScoreSync } from "../hooks/useScoreSync";


/** Live score sync countdown for the header. */
export default function EspnUpdateTimer({ className = "" }) {
    const { status, unavailable } = useScoreSync();
    const [now, setNow] = useState(() => performance.now());
    useEffect(() => {
        let active = true;
        const synchronize = async () => {
            try {
                const data = await getData("/espn/status");
                if (!active) return;
                publish({ status: { ...data, receivedAt: performance.now() }, unavailable: false });
                if (data.succeeded) publishScoreRevision(data.last_completed_at);
            } catch { if (active) publish({ ...snapshot, unavailable: true }); }
        };
        synchronize();
        const sync = window.setInterval(synchronize, 5000);
        const tick = window.setInterval(() => setNow(performance.now()), 1000);
        window.addEventListener("focus", synchronize);
        return () => { active = false; window.clearInterval(sync); window.clearInterval(tick); window.removeEventListener("focus", synchronize); };
    }, []);
    const remaining = status?.next_update_at ? Math.max(0, Math.ceil((Date.parse(status.next_update_at) - Date.parse(status.server_time) - Math.max(0, now - status.receivedAt)) / 1000)) : null;
    const countdown = remaining == null ? null : `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}`;
    const serverNow = Date.parse(status?.server_time) + Math.max(0, now - (status?.receivedAt ?? now));
    const health = scoreSyncHealth(status, serverNow, unavailable);
    const lastSuccess = formatUpdateTime(status?.last_success_at ?? (status?.succeeded ? status.last_completed_at : null));
    let label = "Connecting…";
    if (unavailable) label = "Unavailable";
    else if (status?.updating) label = "Updating…";
    else if (health === "stale") label = "Scores stale";
    else if (health === "failed") label = "Refresh failed";
    else if (countdown && remaining > 0) label = `Next in ${countdown}`;
    else if (status) label = "Update due";
    const updating = status?.updating && !unavailable;
    const healthy = health === "current";
    const dot = updating ? "bg-accent animate-pulse" : healthy ? "bg-positive" : "bg-slate-600";
    return <div className={`flex items-center gap-2 text-[13px] text-slate-500 ${className}`} title={lastSuccess ? `Last successful ESPN refresh: ${lastSuccess}` : "No successful ESPN refresh recorded"}>
        <span aria-hidden="true" className={`h-1.5 w-1.5 shrink-0 rounded-full transition-colors ${dot}`} />
        <span className="hidden xl:inline">{lastSuccess ? `Scores checked ${lastSuccess}` : "Scores"}</span>
        <span className="font-medium tabular-nums text-slate-400" role="timer" aria-label={`ESPN scores: ${label}. ${lastSuccess ? `Last successful refresh ${lastSuccess}` : "No successful refresh recorded"}` }>{label}</span>
    </div>;
}
