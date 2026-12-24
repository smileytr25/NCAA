import { useCallback, useEffect, useState } from "react";
import { Bell, BellOff, Send } from "lucide-react";
import { getData, sendData } from "../services/apiClient";
import { Select } from "./ui";

// The Courtside Mac app answers these messages (permission, background job, test alert); a browser has no bridge.
const bridge = () => globalThis.window?.webkit?.messageHandlers?.courtside;

const KINDS = [
    ["upsets", "Upset alerts", "A ranked team trailing late, and every ranked team that goes down."],
    ["close", "Close games", "Within five points in the last three minutes, and overtime."],
    ["finals", "Final scores", "When a game in your scope ends."],
];
const SCOPES = [["ranked_watchlist", "Ranked teams and my watchlists"], ["watchlist", "Only my watchlists"], ["all", "Every Division I game"]];

/** Mac notifications for upsets, close games and finals, delivered even when Courtside is closed. */
export default function NotificationSettings() {
    const [settings, setSettings] = useState(null);
    const [error, setError] = useState(null);
    const [system, setSystem] = useState(null);       // { status: "authorized" | "denied" | "not_determined", agent }
    const [busy, setBusy] = useState(false);
    const [tested, setTested] = useState(false);
    const native = Boolean(bridge());

    useEffect(() => {
        let active = true;
        getData("/app/notifications").then((data) => active && setSettings(data)).catch((reason) => active && setError(reason.message));
        const onStatus = (event) => { setSystem(event.detail); setBusy(false); };
        window.addEventListener("courtside-notifications", onStatus);
        bridge()?.postMessage({ action: "notificationStatus" });
        return () => { active = false; window.removeEventListener("courtside-notifications", onStatus); };
    }, []);

    const save = useCallback(async (changes) => {
        setSettings((current) => ({ ...current, ...changes }));
        try {
            setSettings(await sendData("/app/notifications", { method: "PUT", body: changes }));
            setError(null);
        } catch (reason) {
            setError(reason.message);
        }
    }, []);

    const toggle = async (enabled) => {
        setBusy(true);
        await save({ enabled });
        bridge()?.postMessage({ action: "notifications", enabled });
    };

    const blocked = system?.status === "denied";
    const on = Boolean(settings?.enabled) && !blocked;
    return <section aria-labelledby="notifications-title" className="card p-6 sm:p-8 lg:col-span-2">
        <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 max-w-2xl">
                <h2 id="notifications-title" className="flex items-center gap-2 text-[17px] font-semibold text-slate-100">
                    {on ? <Bell aria-hidden="true" size={17} strokeWidth={2} className="text-accent" /> : <BellOff aria-hidden="true" size={17} strokeWidth={2} className="text-slate-500" />}
                    Mac notifications
                </h2>
                <p className="mt-1.5 text-[14px] leading-6 text-slate-400">Upset alerts, close finishes and final scores, delivered to this Mac even when Courtside is closed. Scores are checked every minute.</p>
            </div>
            <label className={`flex items-center gap-3 text-[14px] text-slate-300 ${native ? "cursor-pointer" : "cursor-not-allowed"}`}>
                <input type="checkbox" role="switch" className="switch disabled:cursor-not-allowed disabled:opacity-40" hidden={!settings}
                    checked={on} disabled={!native || !settings || busy} onChange={(event) => toggle(event.target.checked)} />
                {settings ? (on ? "On" : "Off") : error ? "Unavailable" : "Loading..."}
            </label>
        </div>

        {!native && <p className="mt-4 rounded-lg bg-white/[0.04] p-3 text-[13px] text-slate-400">Notifications come from the Courtside Mac app. Open Courtside there to turn them on.</p>}
        {blocked && <p role="alert" className="mt-4 rounded-lg bg-caution/10 p-3 text-[13px] text-caution">macOS is blocking Courtside’s notifications. Allow them in System Settings → Notifications → Courtside, then turn this on again.</p>}
        {error && <p role="alert" className="mt-4 text-[13px] text-negative">Couldn’t save notification settings ({error}).</p>}

        {settings && <div className={`mt-6 grid gap-6 border-t border-line pt-6 lg:grid-cols-[minmax(0,1fr)_18rem] ${on ? "" : "opacity-50"}`}>
            <fieldset disabled={!on} className="space-y-4">
                <legend className="sr-only">Alert types</legend>
                {KINDS.map(([key, label, detail]) => <label key={key} className="flex cursor-pointer items-start gap-3">
                    <input type="checkbox" role="switch" className="switch mt-0.5 shrink-0" checked={Boolean(settings[key])} onChange={(event) => save({ [key]: event.target.checked })} />
                    <span><span className="block text-[14px] font-medium text-slate-200">{label}</span><span className="block text-[13px] text-slate-500">{detail}</span></span>
                </label>)}
            </fieldset>
            <div className="space-y-4">
                <div>
                    <label htmlFor="notification-scope" className="field-label">Close games and finals for</label>
                    <Select id="notification-scope" size="sm" wrapClassName="w-full" value={settings.scope} disabled={!on} onChange={(event) => save({ scope: event.target.value })}>
                        {SCOPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                    </Select>
                    <p className="mt-1.5 text-[12px] text-slate-500">Upset alerts always cover every ranked team.</p>
                </div>
                <button type="button" disabled={!on} onClick={() => { bridge()?.postMessage({ action: "testNotification" }); setTested(true); }} className="btn btn-secondary btn-sm disabled:opacity-40">
                    <Send aria-hidden="true" size={14} strokeWidth={2} />Send a test
                </button>
                {tested && <p role="status" className="text-[12px] text-slate-500">Sent. It should appear in the top-right corner.</p>}
            </div>
        </div>}
    </section>;
}
