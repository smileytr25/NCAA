import { useEffect, useState } from "react";
import { Shirt } from "lucide-react";
import { TEAM_THEMES } from "../../../lib/teamTheme";
import PivotMascot from "../PivotMascot";
import { loadWardrobe, outfitFor, usePivotOutfit } from "./outfit";

const MOODS = [["idle", "Idle"], ["moving", "Walking"], ["working", "Working"], ["done", "Done"]];

/** Settings card: preview Pivot's outfit in 3D and pick a school (or none). */
export default function WardrobePanel() {
    const { outfit, choice, setChoice } = usePivotOutfit();
    const [data, setData] = useState(null);
    const [mood, setMood] = useState("idle");
    useEffect(() => { loadWardrobe().then(setData).catch(() => setData(null)); }, []);
    const preview = choice === "auto" || choice === "none" ? outfit : outfitFor(choice, data);
    const ids = new Set(data ? Object.keys(data.LOOKS) : []);
    const schools = TEAM_THEMES.filter((team) => ids.has(team.id)).sort((a, b) => a.name.localeCompare(b.name));
    const pieces = preview?.parts?.filter((part) => part.label) || [];
    return <section aria-labelledby="wardrobe-title" className="card mt-6 p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="max-w-lg">
                <h2 id="wardrobe-title" className="flex items-center gap-2 text-[17px] font-semibold text-slate-100"><Shirt aria-hidden="true" size={17} />Pivot’s wardrobe</h2>
                <p className="mt-1.5 text-[14px] leading-6 text-slate-400">Pivot dresses for your favorite team automatically. Each of the {schools.length || 361} schools has its own hand-built 3D look, drawn from its mascot, history and traditions.</p>
            </div>
            <label className="flex flex-col gap-1.5 text-[13px] text-slate-400">Outfit
                <select value={choice} onChange={(event) => setChoice(event.target.value)} className="field select-wrap min-w-[15rem] text-[14px]">
                    <option value="auto">Auto: match my favorite team</option>
                    <option value="none">Classic Pivot (no outfit)</option>
                    <optgroup label="Any school">{schools.map((team) => <option key={team.id} value={team.id}>{team.name} {team.nickname}</option>)}</optgroup>
                </select>
            </label>
        </div>
        <div className="mt-6 grid gap-6 sm:grid-cols-[13rem_minmax(0,1fr)]">
            <div className="flex flex-col items-center gap-3 rounded-2xl bg-canvas/60 p-3 ring-1 ring-line">
                <PivotMascot mood={mood === "moving" ? "idle" : mood} moving={mood === "moving"} facing={-1} size={190} outfit={preview} pose={mood === "idle" ? "wave" : undefined} />
                <div className="flex flex-wrap justify-center gap-1" role="group" aria-label="Preview">{MOODS.map(([key, text]) =>
                    <button key={key} type="button" aria-pressed={mood === key} onClick={() => setMood(key)} className="chip text-[11.5px]" data-active={mood === key}>{text}</button>)}</div>
            </div>
            <div className="min-w-0">
                {!preview && <p className="text-[14px] leading-6 text-slate-400">{choice === "none" ? "Pivot is wearing just the headset." : "Choose a favorite team above to dress Pivot in its colors and traditions."}</p>}
                {preview && <>
                    <p className="text-[15px] font-semibold text-slate-100">{preview.team} {preview.nickname}</p>
                    <p className="mt-1 text-[14px] leading-6 text-slate-300">{preview.story}.</p>
                    {pieces.length > 0 && <ul className="mt-4 grid gap-x-6 gap-y-1.5 text-[13px] sm:grid-cols-2">{pieces.map((part, index) =>
                        <li key={`${part.kind}-${index}`} className="flex gap-2 text-slate-300"><span aria-hidden="true" className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: preview.palette.p }} />{part.label}</li>)}</ul>}
                    <p className="mt-4 text-[12px] text-slate-500">Original artwork in school colors; no team logos are used. Nicknames that refer to Native peoples or religious figures get fan gear and regional touches instead of a costume.</p>
                </>}
            </div>
        </div>
    </section>;
}
