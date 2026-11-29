import { useCallback, useEffect, useState } from "react";
import { ExternalLink, Globe } from "lucide-react";
import { getData, sendData } from "../services/apiClient";
import { Select } from "./ui";

/**
 * Watch in Chrome: streaming links open in one Chrome profile you're signed in to, never Guest. Chrome (not Safari)
 * lets Pivot read the game clock off your screen, because Safari blanks protected video in captures.
 */
export default function ChromeSettings() {
    const [state, setState] = useState(null);
    const [error, setError] = useState(null);
    const [opened, setOpened] = useState(false);

    useEffect(() => {
        let active = true;
        getData("/app/chrome").then((data) => active && setState(data)).catch((reason) => active && setError(reason.message));
        return () => { active = false; };
    }, []);

    const save = useCallback(async (changes) => {
        setState((current) => ({ ...current, ...changes }));
        try {
            setState(await sendData("/app/chrome", { method: "PUT", body: changes }));
            setError(null);
        } catch (reason) {
            setError(reason.message);
        }
    }, []);

    const openChrome = async () => {
        setOpened(false);
        try {
            await sendData("/app/chrome/open", { body: { profile: state.profile } });
            setOpened(true);
            setError(null);
        } catch (reason) {
            setError(reason.message);
        }
    };

    if (!state) return error ? <section className="card p-6 sm:p-8 lg:col-span-2"><p className="text-[13px] text-negative">{error}</p></section> : null;
    const known = state.profiles || [];
    const courtsideExists = known.some((row) => row.dir === state.courtside_profile);
    return <section aria-labelledby="chrome-title" className="card p-6 sm:p-8 lg:col-span-2">
        <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 max-w-2xl">
                <h2 id="chrome-title" className="flex items-center gap-2 text-[17px] font-semibold text-slate-100">
                    <Globe aria-hidden="true" size={17} strokeWidth={2} className={state.chrome && state.installed ? "text-accent" : "text-slate-500"} />
                    Watch in Chrome
                </h2>
                <p className="mt-1.5 text-[14px] leading-6 text-slate-400">Streaming links (YouTube TV, Peacock, Fubo and others) open in Chrome, in the profile you pick here. Pivot needs Chrome to follow the game clock on your screen; Safari hides protected video from it.</p>
            </div>
            <input type="checkbox" role="switch" aria-label="Open streaming sites in Chrome" className="switch disabled:cursor-not-allowed disabled:opacity-40"
                checked={Boolean(state.chrome)} disabled={!state.installed} onChange={(event) => save({ chrome: event.target.checked })} />
        </div>
        {!state.installed ? <p className="mt-5 text-[13px] leading-6 text-slate-400">Google Chrome isn’t in your Applications folder. Install it from google.com/chrome, then come back here.</p>
            : state.chrome && <div className="mt-6 space-y-4">
                <label className="block">
                    <span className="mb-1.5 block text-[13px] font-medium text-slate-300">Chrome profile</span>
                    <Select value={state.profile || ""} onChange={(event) => save({ profile: event.target.value || null })} className="max-w-md">
                        <option value="">Choose a profile…</option>
                        {known.map((row) => <option key={row.dir} value={row.dir}>{row.name}{row.email ? ` · ${row.email}` : ""}</option>)}
                        {!courtsideExists && <option value={state.courtside_profile}>New profile just for Courtside</option>}
                    </Select>
                </label>
                <div className="flex flex-wrap items-center gap-3">
                    <button type="button" onClick={openChrome} disabled={!state.profile} className="btn btn-secondary btn-sm">
                        <ExternalLink aria-hidden="true" size={14} />Open Chrome to sign in to YouTube TV
                    </button>
                    {opened && <span role="status" className="text-[13px] text-slate-400">Chrome is open in that profile. Sign in once; Courtside will use it from now on.</span>}
                </div>
                {!state.profile && <p className="text-[13px] leading-6 text-caution">Pick a profile, or Chrome reopens in whatever profile it used last, which may be Guest.</p>}
            </div>}
        {error && <p className="mt-4 text-[13px] text-negative">{error}</p>}
    </section>;
}
