import { useContext } from "react";
import { Check, RotateCcw } from "lucide-react";
import { ThemeContext } from "../context/theme";
import { TEAM_THEMES } from "../lib/teamTheme";
import { PageHeading, PageShell, TeamMark } from "../components/ui";
import SearchPicker from "../components/SearchPicker";
import WardrobePanel from "../components/companion/wardrobe/WardrobePanel";

export default function Settings() {
    const { favoriteTeam, selectTeam, saved } = useContext(ThemeContext);
    const options = TEAM_THEMES.map((team) => ({ value: team.id, label: team.name, subtitle: team.nickname, logo: team.logo }));

    return <PageShell>
        <PageHeading title="Settings" description="Make Courtside yours." />
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
            <section className="card p-6 sm:p-8">
                <h2 className="text-[17px] font-semibold text-slate-100">Favorite team</h2>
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
                    <div className="flex gap-4">{[["Primary", favoriteTeam?.primary || "#ff8a3d"], ["Secondary", favoriteTeam?.secondary || "#151517"]].map(([label, color]) => <div key={label} className="flex items-center gap-2.5"><span className="h-7 w-7 rounded-full" style={{ background: color, boxShadow: "inset 0 0 0 1px rgb(255 255 255 / 0.15)" }} /><span><span className="block text-[13px] text-slate-300">{label}</span><span className="block font-mono text-[12px] uppercase text-slate-500">{color}</span></span></div>)}</div>
                    <div className="inset-panel space-y-4 p-4" aria-hidden="true">
                        <p className="text-[12px] font-medium text-slate-500">Preview</p>
                        <div className="flex flex-wrap items-center gap-2"><span className="btn btn-primary btn-sm">Primary</span><span className="badge badge-accent">AP #4</span><span className="text-[14px] font-medium text-accent">Link</span></div>
                        <div className="meter"><span style={{ width: "68%" }} /></div>
                    </div>
                    <p className="text-[12px] leading-5 text-slate-500">Team colors come from ESPN’s college team directory and are adjusted for contrast.</p>
                </div>
            </section>
        </div>
        <WardrobePanel />
    </PageShell>;
}
