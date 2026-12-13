import { useContext, useEffect, useState } from "react";
import { Bell, Check, Palette, RotateCcw, Sparkles, Tv } from "lucide-react";
import { getData, sendData } from "../services/apiClient";
import { modelName } from "../lib/claudeModels";
import { ThemeContext } from "../context/theme";
import { TEAM_THEMES } from "../lib/teamTheme";
import { PageHeading, PageShell, TeamMark } from "../components/ui";
import SearchPicker from "../components/SearchPicker";
import { UpdatesCard } from "../components/AppUpdates";
import NotificationSettings from "../components/NotificationSettings";
import StreamingSettings from "../components/StreamingSettings";
import ChromeSettings from "../components/ChromeSettings";

function money(value, digits = 2) {
    return value == null ? "—" : `$${Number(value).toFixed(digits)}`;
}

// The Claude API key Pivot uses: kept in this Mac's Keychain (a key in the project's .env takes precedence).
function ClaudeKey({ onChange }) {
    const [state, setState] = useState(null);
    const [value, setValue] = useState("");
    const [error, setError] = useState(null);
    const [saving, setSaving] = useState(false);
    useEffect(() => { getData("/app/claude-key").then(setState).catch(() => setState({ configured: false, source: null })); }, []);
    const save = async (event) => {
        event.preventDefault();
        setSaving(true);
        try { setState(await sendData("/app/claude-key", { method: "PUT", body: { key: value } })); setValue(""); setError(null); onChange?.(); }
        catch (reason) { setError(reason.message); }
        finally { setSaving(false); }
    };
    const remove = async () => { setState(await sendData("/app/claude-key", { method: "DELETE" })); onChange?.(); };
    if (!state) return null;
    if (state.source === "env") return <p className="mt-4 text-[13px] text-slate-500">Using the Claude API key from this project’s .env file.</p>;
    return <form onSubmit={save} className="mt-5 space-y-2">
        <label htmlFor="claude-key" className="field-label">Claude API key</label>
        {state.configured
            ? <div className="flex flex-wrap items-center gap-3"><p className="inline-flex items-center gap-1.5 text-[13px] text-slate-300"><Check aria-hidden="true" size={15} strokeWidth={2.4} className="text-positive" />Saved in this Mac’s Keychain</p><button type="button" onClick={remove} className="btn btn-ghost btn-sm">Remove</button></div>
            : <div className="flex flex-wrap gap-2">
                <input id="claude-key" type="password" autoComplete="off" spellCheck={false} value={value} onChange={(event) => setValue(event.target.value)} placeholder="sk-ant-…" className="field field-sm min-w-0 flex-1 sm:max-w-sm" />
                <button type="submit" disabled={!value.trim() || saving} className="btn btn-primary btn-sm">{saving ? "Saving…" : "Save key"}</button>
            </div>}
        {!state.configured && <p className="text-[12px] text-slate-500">Pivot reports need your own key from <a href="https://platform.claude.com" target="_blank" rel="noreferrer" className="link">platform.claude.com</a>. Usage bills to that account. Everything else in Courtside works without one.</p>}
        {error && <p role="alert" className="text-[13px] text-negative">{error}</p>}
    </form>;
}

// Month-to-date Claude spend for Pivot reports, against the monthly budget guard.
function PivotSpend() {
    const [state, setState] = useState({ loading: true });
    const [version, setVersion] = useState(0);
    useEffect(() => {
        let active = true;
        getData("/assessments/status")
            .then((data) => active && setState({ data }))
            .catch((reason) => active && setState({ error: reason.message }));
        return () => { active = false; };
    }, [version]);
    const { data, error, loading } = state;
    const spend = data?.spend;
    const provider = data?.provider;
    const share = spend?.budget_usd ? Math.min(100, (100 * spend.spent_usd) / spend.budget_usd) : 0;
    return <section aria-labelledby="pivot-spend-title" className="card p-6 sm:p-8 lg:col-span-2">
        <h2 id="pivot-spend-title" className="text-[17px] font-semibold text-slate-100">Pivot on Claude</h2>
        <p className="mt-1.5 max-w-2xl text-[14px] leading-6 text-slate-400">Reports are written by {modelName(data?.model || "claude-haiku-5-5")}; deep dives use {modelName(data?.deep_model || "claude-sonnet-5-5")}. New reports stop when this month’s spend reaches the budget.</p>
        {loading && <p className="mt-4 text-[13px] text-slate-500">Loading spend…</p>}
        {error && <p role="alert" className="mt-4 text-[13px] text-negative">Can’t reach the Courtside API ({error}).</p>}
        {provider && !provider.configured && <p className="mt-4 rounded-lg bg-caution/10 p-3 text-[13px] text-caution">{provider.message}</p>}
        <ClaudeKey onChange={() => setVersion((value) => value + 1)} />
        {spend && <div className="mt-5 space-y-5">
            <div>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <p className="text-[13px] text-slate-400">{spend.month} spend</p>
                    <p className="tabular-nums text-[15px] font-semibold text-slate-100">{money(spend.spent_usd)} <span className="text-[13px] font-normal text-slate-500">of {money(spend.budget_usd)}</span></p>
                </div>
                <div className="meter mt-2" role="meter" aria-valuemin={0} aria-valuemax={spend.budget_usd} aria-valuenow={spend.spent_usd} aria-label="Spend against budget"><span style={{ width: `${share}%` }} /></div>
                <p className="mt-2 text-[12px] text-slate-500">{spend.blocked ? `Budget reached; new reports resume ${spend.resets_on}.` : `${money(spend.remaining_usd)} left · resets ${spend.resets_on}`}</p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
                <div className="inset-panel p-4"><p className="text-[12px] text-slate-500">Reports this month</p><p className="mt-1 tabular-nums text-[20px] font-semibold text-slate-100">{spend.reports}</p></div>
                <div className="inset-panel p-4"><p className="text-[12px] text-slate-500">Average cost per report</p><p className="mt-1 tabular-nums text-[20px] font-semibold text-slate-100">{money(spend.average_usd, 4)}</p></div>
            </div>
            {spend.by_model.length > 0 && <table className="w-full text-left text-[13px]">
                <caption className="sr-only">Spend by model this month</caption>
                <thead><tr className="text-[12px] text-slate-500"><th className="py-1.5 font-medium">Model</th><th className="py-1.5 text-right font-medium">Reports</th><th className="py-1.5 text-right font-medium">Failed</th><th className="py-1.5 text-right font-medium">Average</th><th className="py-1.5 text-right font-medium">Spend</th></tr></thead>
                <tbody>{spend.by_model.map((row) => <tr key={row.model} className="border-t border-line text-slate-300">
                    <td className="py-2">{modelName(row.model)}</td><td className="py-2 text-right tabular-nums">{row.reports}</td><td className="py-2 text-right tabular-nums">{row.failed}</td>
                    <td className="py-2 text-right tabular-nums">{money(row.average_usd, 4)}</td><td className="py-2 text-right tabular-nums">{money(row.cost_usd, 4)}</td></tr>)}</tbody>
            </table>}
        </div>}
    </section>;
}

export default function Settings() {
    const { favoriteTeam, selectTeam, saved } = useContext(ThemeContext);
    const options = TEAM_THEMES.map((team) => ({ value: team.id, label: team.name, subtitle: team.nickname, logo: team.logo }));

    return <PageShell>
        <PageHeading title="Settings" description="Make Courtside yours." />
        <nav className="settings-links" aria-label="Settings sections">
            {[[Palette,"Appearance","appearance"],[Bell,"Notifications","notifications-title"],[Tv,"Streaming","streaming-title"],[Sparkles,"Pivot","pivot-spend-title"]].map(([Icon,label,id])=>
                <button key={id} type="button" onClick={()=>document.getElementById(id)?.scrollIntoView({block:"start"})}><Icon size={16}/>{label}</button>)}
        </nav>
        <div className="settings-body grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
            <section className="card p-6 sm:p-8">
                <h2 id="appearance" className="text-[17px] font-semibold text-slate-100">Favorite team</h2>
                <p className="mb-6 mt-1.5 max-w-lg text-[14px] leading-6 text-slate-400">Its colors tint buttons, highlights, and charts across the site. This doesn’t change the season or date you’re viewing.</p>
                <SearchPicker label="Team" value={favoriteTeam?.id || ""} options={options} onSelect={selectTeam} showLogo placeholder="Search college teams" />
                <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
                    <p role="status" className="inline-flex items-center gap-1.5 text-[13px] text-slate-400">{saved ? <><Check aria-hidden="true" size={15} strokeWidth={2.4} className="text-positive" />Saved in this browser</> : "Applied for this visit; browser storage is unavailable"}</p>
                    <button type="button" disabled={!favoriteTeam} onClick={() => selectTeam(null)} className="btn btn-ghost btn-sm"><RotateCcw aria-hidden="true" size={14} strokeWidth={2} />Restore default colors</button>
                </div>
            </section>
            <section aria-label="Current theme" className="card overflow-hidden">
                <div className="flex items-center gap-4 p-6" style={{ boxShadow: "inset 0 -1px 0 var(--color-line)" }}>
                    {favoriteTeam ? <TeamMark name={favoriteTeam.name} src={favoriteTeam.logo} size="h-12 w-12" /> : <span aria-hidden="true" className="h-12 w-12 rounded-full bg-accent" />}
                    <div className="min-w-0"><p className="text-[13px] text-slate-400">Current palette</p><p className="truncate text-[17px] font-semibold text-slate-100">{favoriteTeam?.name || "Courtside default"}</p>{favoriteTeam?.nickname && <p className="text-[13px] text-slate-500">{favoriteTeam.nickname}</p>}</div>
                </div>
                <div className="space-y-5 p-6">
                    <div className="flex gap-4">{[["Primary", favoriteTeam?.primary || "#ff8444"], ["Secondary", favoriteTeam?.secondary || "#111923"]].map(([label, color]) => <div key={label} className="flex items-center gap-2.5"><span className="h-7 w-7 rounded-full" style={{ background: color, boxShadow: "inset 0 0 0 1px rgb(255 255 255 / 0.15)" }} /><span><span className="block text-[13px] text-slate-300">{label}</span><span className="block font-mono text-[12px] uppercase text-slate-500">{color}</span></span></div>)}</div>
                    <div className="inset-panel space-y-4 p-4" aria-hidden="true">
                        <p className="text-[12px] font-medium text-slate-500">Preview</p>
                        <div className="flex flex-wrap items-center gap-2"><span className="btn btn-primary btn-sm">Primary</span><span className="badge badge-accent">AP #4</span><span className="text-[14px] font-medium text-accent">Link</span></div>
                        <div className="meter"><span style={{ width: "68%" }} /></div>
                    </div>
                    <p className="text-[12px] leading-5 text-slate-500">Team colors come from ESPN’s college team directory and are adjusted for contrast.</p>
                </div>
            </section>
            <NotificationSettings />
            <StreamingSettings />
            <ChromeSettings />
            <UpdatesCard />
            <PivotSpend />
        </div>
    </PageShell>;
}
