import { useEffect, useState } from "react";
import { Check, MonitorPlay, Search, Tv } from "lucide-react";
import { sendData } from "../services/apiClient";
import { useTv } from "../lib/streaming";

const KINDS = [
    ["google", "Google TV", "Pair once with the code your TV shows. With network debugging on (TV Settings › System › Developer options) and this Mac allowed, YouTube TV searches for the game and starts it, in about 45 seconds; otherwise the service’s app opens."],
    ["roku", "Roku", "Roku only lets apps be opened, not a particular game, so find the game there."],
];

/** Choose the TV that "TV" buttons open your streaming app on: a Google TV (paired by code) or a Roku. */
export default function TvSettings() {
    const { tv, setTv } = useTv();
    const [kind, setKind] = useState(tv?.kind || "google");
    const [devices, setDevices] = useState(null);
    const [host, setHost] = useState("");
    const [pairing, setPairing] = useState(null);   // { host, name } while the TV shows a code
    const [code, setCode] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);

    const [appHost, setAppHost] = useState(null);   // The TV that has the Courtside app, kept connected by this Mac.
    const [appNote, setAppNote] = useState(null);
    const [cloud, setCloud] = useState(null);   // The cloud server the TV and phone use while the Mac is off.
    const [staticSite, setStaticSite] = useState(null);   // Or, without one, the static site (GitHub Pages).
    const [cloudNote, setCloudNote] = useState(null);

    useEffect(() => {
        sendData("/tv/app", { method: "GET" }).then((data) => setAppHost(data.host || null)).catch(() => {});
        sendData("/devices", { method: "GET" }).then((data) => { setCloud(data.cloud || null); setStaticSite(data.static || null); }).catch(() => {});
    }, []);

    const run = async (work) => {
        setBusy(true); setError(null);
        try { await work(); } catch (reason) { setError(reason.message); } finally { setBusy(false); }
    };
    const find = () => run(async () => {
        const data = await sendData(`/tv/${kind}`, { method: "GET" });
        setDevices(data.devices || []);
        if (!data.devices?.length) setError(data.error || "Nothing answered. Make sure the TV is on and on the same Wi-Fi, or enter its IP address (Google TV: Settings › Network & Internet › your network; Roku: Settings › Network › About).");
    });
    const choose = (device) => run(async () => {
        if (kind === "roku") {
            const data = await sendData("/tv/roku", { method: "GET", params: { host: device.host } });
            setTv({ kind, ...data.devices[0] });
            return;
        }
        await sendData("/tv/google/pair", { body: { host: device.host } });
        setPairing(device); setCode("");
    });
    const confirm = () => run(async () => {
        const data = await sendData("/tv/google/pair", { body: { host: pairing.host, code } });
        setTv({ kind: "google", host: pairing.host, name: data.name || pairing.name || "Google TV" });
        setPairing(null); setDevices(null); setHost("");
    });

    const putOnTv = () => run(async () => {
        setAppNote(null);
        const data = await sendData("/tv/app", { body: { host: tv.host } });
        setAppHost(data.host);
        setAppNote(`Courtside is open on ${tv.name}. Next time, find it in the TV’s apps row.`);
    });
    const disconnectApp = () => run(async () => {
        await sendData("/tv/app", { method: "DELETE" });
        setAppHost(null); setAppNote(null);
    });
    const appHere = tv?.kind === "google" && appHost === tv.host;

    return <div className="mt-6 border-t border-line pt-5">
        <h3 className="inline-flex items-center gap-1.5 text-[14px] font-semibold text-slate-100"><Tv aria-hidden="true" size={15} strokeWidth={2} />Watch on your TV</h3>
        <p className="mt-1 max-w-lg text-[13px] leading-5 text-slate-400">With a TV chosen, each game gets a TV button that opens your first matching service there.</p>
        {tv && <div className="mt-3 flex flex-wrap items-center gap-3">
            <p className="inline-flex items-center gap-1.5 text-[13px] text-slate-300"><Check aria-hidden="true" size={15} strokeWidth={2.4} className="text-positive" />{tv.name} <span className="text-slate-500">· {tv.kind === "google" ? "Google TV" : "Roku"} · {tv.host}</span></p>
            <button type="button" onClick={() => setTv(null)} className="btn btn-ghost btn-sm">Forget</button>
        </div>}
        {tv?.kind === "google" && <div className="mt-4 rounded-xl border border-line p-4">
            <p className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-slate-100"><MonitorPlay aria-hidden="true" size={15} strokeWidth={2} />Courtside on the TV</p>
            <p className="mt-1 max-w-lg text-[12px] leading-5 text-slate-400">
                {appHere
                    ? "Courtside is in the TV’s apps row. Use the remote’s arrows to move and OK to choose; Back goes back a page. It works while Courtside is running on this Mac."
                    : "Add Courtside to the TV’s apps row and browse it with the remote. It loads from this Mac (nothing is opened to the network), so it works while Courtside is running here. Needs network debugging on, like Pivot on the TV."}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" disabled={busy} onClick={putOnTv} className="btn btn-secondary btn-sm">{busy ? "Working…" : appHere ? `Open on ${tv.name}` : `Put Courtside on ${tv.name}`}</button>
                {appHere && <button type="button" disabled={busy} onClick={disconnectApp} className="btn btn-ghost btn-sm">Stop connecting</button>}
            </div>
            {appNote && <p className="mt-2 text-[12px] text-positive">{appNote}</p>}
            {cloud && <div className="mt-4 border-t border-line pt-4">
                <p className="text-[13px] font-semibold text-slate-100">When this Mac is off</p>
                <p className="mt-1 max-w-lg text-[12px] leading-5 text-slate-400">The TV app and your phone use Courtside at <span className="font-mono text-slate-300">{cloud.url.replace("https://", "")}</span> (everything but Watch with Pivot). On your phone, open the link below, then Share › Add to Home Screen.</p>
                <p className="mt-2 break-all font-mono text-[12px] text-slate-300">{cloud.pair}</p>
                <p className="mt-1 text-[12px] text-slate-500">Or enter the code <span className="font-mono text-slate-300">{cloud.code}</span></p>
                <button type="button" disabled={busy} onClick={() => run(async () => { await sendData("/tv/app/cloud", { body: {} }); setCloudNote("The TV app will use it whenever the Mac is off."); })} className="btn btn-ghost btn-sm mt-3">Give the TV this server</button>
                {cloudNote && <p className="mt-2 text-[12px] text-positive">{cloudNote}</p>}
            </div>}
            {!cloud && staticSite && <div className="mt-4 border-t border-line pt-4">
                <p className="text-[13px] font-semibold text-slate-100">When this Mac is off</p>
                <p className="mt-1 max-w-lg text-[12px] leading-5 text-slate-400">The TV app and your phone use Courtside’s site, with live scores straight from ESPN (no Watch with Pivot or Open on TV). On your phone, open it in Safari, then Share › Add to Home Screen:</p>
                <p className="mt-2 break-all font-mono text-[12px] text-slate-300">{staticSite}/</p>
                <button type="button" disabled={busy} onClick={() => run(async () => { await sendData("/tv/app/cloud", { body: {} }); setCloudNote("The TV app will use the site whenever the Mac is off."); })} className="btn btn-ghost btn-sm mt-3">Give the TV this site</button>
                {cloudNote && <p className="mt-2 text-[12px] text-positive">{cloudNote}</p>}
            </div>}
        </div>}
        <div role="radiogroup" aria-label="TV type" className="mt-3 flex gap-2">
            {KINDS.map(([value, label]) => <button key={value} type="button" role="radio" aria-checked={kind === value}
                onClick={() => { setKind(value); setDevices(null); setPairing(null); setError(null); }}
                className={`btn btn-sm ${kind === value ? "btn-secondary" : "btn-ghost"}`}>{label}</button>)}
        </div>
        <p className="mt-2 max-w-lg text-[12px] leading-5 text-slate-500">{KINDS.find(([value]) => value === kind)[2]}</p>
        {pairing ? <form onSubmit={(event) => { event.preventDefault(); if (code.trim()) confirm(); }} className="mt-3 flex flex-wrap items-center gap-2">
            <label htmlFor="tv-code" className="text-[13px] text-slate-300">Code on {pairing.name || "your TV"}</label>
            <input id="tv-code" value={code} onChange={(event) => setCode(event.target.value)} autoComplete="off" spellCheck={false} maxLength={8} className="field field-sm w-28 font-mono uppercase" autoFocus />
            <button type="submit" disabled={busy || !code.trim()} className="btn btn-primary btn-sm">{busy ? "Pairing…" : "Pair"}</button>
            <button type="button" onClick={() => setPairing(null)} className="btn btn-ghost btn-sm">Cancel</button>
        </form> : <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={find} className="btn btn-secondary btn-sm"><Search aria-hidden="true" size={14} strokeWidth={2} />{busy ? "Looking…" : `Find ${kind === "google" ? "Google TVs" : "Roku players"}`}</button>
            <form onSubmit={(event) => { event.preventDefault(); if (host.trim()) choose({ host: host.trim() }); }} className="flex gap-2">
                <label htmlFor="tv-host" className="sr-only">TV IP address</label>
                <input id="tv-host" value={host} onChange={(event) => setHost(event.target.value)} placeholder="or IP, e.g. 192.168.1.40" inputMode="decimal" className="field field-sm w-48" />
                <button type="submit" disabled={busy || !host.trim()} className="btn btn-ghost btn-sm">{kind === "google" ? "Pair" : "Use"}</button>
            </form>
        </div>}
        {!pairing && devices?.length > 0 && <ul className="mt-3 flex flex-wrap gap-2">{devices.map((device) =>
            <li key={device.host}><button type="button" disabled={busy} onClick={() => choose(device)} className="btn btn-ghost btn-sm">{kind === "google" ? "Pair with " : ""}{device.name}<span className="text-slate-500">{device.host}</span></button></li>)}
        </ul>}
        {error && <p role="alert" className="mt-2 text-[13px] text-negative">{error}</p>}
    </div>;
}
