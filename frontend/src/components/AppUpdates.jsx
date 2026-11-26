import { useCallback, useEffect, useRef, useState } from "react";
import { Download, RefreshCw, X } from "lucide-react";
import { getData, sendData } from "../services/apiClient";

const POLL_MS = 60 * 1000;

function when(value) {
    if (!value) return "never";
    const date = new Date(value);
    const minutes = Math.round((Date.now() - date.getTime()) / 60000);
    if (minutes < 1) return "just now";
    if (minutes < 60) return `${minutes} min ago`;
    return date.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

// Waits for the API to come back on a new commit (it restarts after a code update), then reloads.
async function waitForRestart(previousHead, onTick) {
    const deadline = Date.now() + 10 * 60 * 1000;
    while (Date.now() < deadline) {
        await new Promise((resolve) => setTimeout(resolve, 2500));
        try {
            const version = await getData("/app/version");
            const status = await getData("/app/updates");
            onTick?.(status);
            if (version.head !== previousHead && !status.updating) return true;
            if (!status.updating && status.error) return false;
        } catch { /* The API is restarting or rebuilding. */ }
    }
    return false;
}

/** Settings card: shows waiting commits, checks on demand, and installs updates. */
export function UpdatesCard() {
    const [status, setStatus] = useState(null);
    const [error, setError] = useState("");
    const [checking, setChecking] = useState(true);
    const [installing, setInstalling] = useState(false);

    // State is only set once the request settles, so effects can call this directly.
    const load = useCallback((refresh = false) => getData("/app/updates", refresh ? { refresh: 1 } : {})
        .then((next) => { setStatus(next); setError(""); })
        .catch((failure) => setError(failure.message))
        .finally(() => setChecking(false)), []);

    const checkNow = () => { setChecking(true); load(true); };

    useEffect(() => {
        load(true);
        const timer = setInterval(() => load(false), POLL_MS);
        return () => clearInterval(timer);
    }, [load]);

    const install = async () => {
        setError("");
        setInstalling(true);
        const previousHead = status?.head;
        const codeUpdate = status?.code_update;
        try {
            setStatus(await sendData("/app/updates/apply", { body: {} }));
            if (codeUpdate) {
                const restarted = await waitForRestart(previousHead, setStatus);
                if (restarted) { window.location.reload(); return; }
                setError("The update didn’t finish. Check the log in ~/Library/Logs/Courtside.");
            } else {
                await new Promise((resolve) => setTimeout(resolve, 3000));
            }
            await load(false);
        } catch (failure) { setError(failure.message); }
        setInstalling(false);
    };

    const toggleAuto = async () => {
        setError("");
        try { setStatus(await sendData("/app/updates/settings", { method: "PUT", body: { auto_update: !status.auto_update } })); }
        catch (failure) { setError(failure.message); }
    };

    const behind = status?.behind || 0;
    const busy = installing || status?.updating;
    return <section id="updates" aria-labelledby="updates-title" className="card p-6 sm:p-8 lg:col-span-2">
        <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
                <h2 id="updates-title" className="flex items-center gap-2 text-[17px] font-semibold text-slate-100">
                    Updates
                    {behind > 0 && <span className="badge badge-accent">{behind} available</span>}
                    {status && !behind && !status.error && <span className="badge badge-positive">Up to date</span>}
                </h2>
                <p className="mt-1.5 max-w-2xl text-[14px] leading-6 text-slate-400">
                    Courtside gets new code and data from {status?.upstream || "GitHub"}. Data-only updates apply without a restart; code updates rebuild and reload the app.
                </p>
            </div>
            <div className="flex flex-wrap gap-2">
                <button type="button" onClick={checkNow} disabled={checking || busy} className="btn btn-ghost btn-sm">
                    <RefreshCw aria-hidden="true" size={14} strokeWidth={2} className={checking ? "animate-spin" : ""} />{checking ? "Checking…" : "Check now"}
                </button>
                <button type="button" onClick={install} disabled={!behind || busy || Boolean(status?.blocked)} className="btn btn-primary btn-sm">
                    <Download aria-hidden="true" size={14} strokeWidth={2} />{busy ? "Updating…" : "Update now"}
                </button>
            </div>
        </div>

        {error && <p role="alert" className="mt-4 text-[13px] text-negative">{error}</p>}
        {status?.error && !error && <p role="alert" className="mt-4 text-[13px] text-negative">Couldn’t reach the repository: {status.error}</p>}
        {status?.blocked && behind > 0 && <p className="callout-caution mt-4 rounded-lg p-3 text-[13px]">{status.blocked}{status.dirty_files?.length ? ` (${status.dirty_files.slice(0, 5).join(", ")}${status.dirty_files.length > 5 ? "…" : ""})` : ""}</p>}
        {busy && <p role="status" className="mt-4 text-[13px] text-slate-400">{status?.code_update ? "Pulling, rebuilding and restarting. The app reloads when it’s ready, which can take a minute." : "Pulling the latest data…"}</p>}

        {status?.commits?.length > 0 && <ul className="mt-5 divide-y divide-line text-[13px]">
            {status.commits.slice(0, 8).map((commit) => <li key={commit.sha} className="flex items-baseline gap-3 py-2">
                <span className="font-mono text-[12px] text-slate-500">{commit.short}</span>
                <span className="min-w-0 flex-1 truncate text-slate-300">{commit.subject}</span>
                <span className="shrink-0 text-[12px] text-slate-500">{when(commit.date)}</span>
            </li>)}
            {status.commits.length > 8 && <li className="py-2 text-[12px] text-slate-500">and {behind - 8} more</li>}
        </ul>}

        {status && <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-5">
            <label className="flex cursor-pointer items-center gap-3 text-[14px] text-slate-300">
                <button type="button" role="switch" aria-checked={status.auto_update} disabled={!status.sync_enabled} onClick={toggleAuto}
                    className={`relative h-6 w-11 shrink-0 rounded-full transition-colors disabled:opacity-40 ${status.auto_update ? "bg-accent" : "bg-white/15"}`}>
                    <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${status.auto_update ? "translate-x-5" : "translate-x-0.5"}`} />
                </button>
                Install updates automatically
            </label>
            <p className="text-[12px] text-slate-500">
                {status.sync_enabled ? `Last checked ${when(status.checked_at)}` : "Turned off by NCAA_REPO_SYNC_ENABLED"}
                {status.head && <> · on <span className="font-mono">{status.head.slice(0, 7)}</span></>}
            </p>
        </div>}
    </section>;
}

/** Offers a reload when the API was updated in the background and now serves a newer site build. */
export function UpdateBanner() {
    const loadedBuild = useRef(undefined);
    const [ready, setReady] = useState(false);
    const [dismissed, setDismissed] = useState(false);

    useEffect(() => {
        let active = true;
        const check = () => getData("/app/version").then((version) => {
            if (!active) return;
            if (loadedBuild.current === undefined) loadedBuild.current = version.frontend_build;
            else if (version.frontend_build && version.frontend_build !== loadedBuild.current) setReady(true);
        }).catch(() => { /* Restarting, or this API predates the endpoint. */ });
        check();
        const timer = setInterval(check, POLL_MS);
        return () => { active = false; clearInterval(timer); };
    }, []);

    if (!ready || dismissed) return null;
    return <div role="status" className="fixed bottom-5 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-full bg-surface px-4 py-2 text-[13px] text-slate-200 shadow-lg ring-1 ring-line">
        Courtside was updated.
        <button type="button" onClick={() => window.location.reload()} className="btn btn-primary btn-sm">Reload</button>
        <button type="button" onClick={() => setDismissed(true)} aria-label="Dismiss" className="text-slate-500 hover:text-slate-200"><X size={15} /></button>
    </div>;
}
