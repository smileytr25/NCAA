import { formatDate } from "../lib/api";
import { useTimepoint } from "../hooks/useTimepoint";
import { Select } from "./ui/Field";

/** Season and point-in-time controls. Every page reads data as of this date. */
export default function TimepointSelector() {
    const { asOf, season, seasons, seasonDates, loading, setAsOf, setSeason } = useTimepoint();
    const seasonMin = seasonDates[seasonDates.length - 1] || "";
    const seasonMax = seasonDates[0] || "";
    return <div className="grid gap-4">
        <label className="block">
            <span className="field-label">Season</span>
            <Select aria-label="Season" value={season || ""} onChange={(event) => setSeason(event.target.value)} disabled={loading || !seasons.length} wrapClassName="w-full">
                {!seasons.length && <option value="">{season || "Season"}</option>}
                {seasons.map((option) => <option key={option} value={option}>{option}</option>)}
            </Select>
        </label>
        <label className="block">
            <span className="field-label">Viewing through</span>
            <input aria-label="Point in time" type="date" min={seasonMin} max={seasonMax} value={asOf} onChange={(event) => setAsOf(event.target.value)} disabled={loading || !seasonDates.length} className="field" title={asOf ? `Viewing through ${formatDate(asOf)}` : "Choose a point in time"} />
        </label>
        <p className="caption">Rankings, records, and forecasts reflect what was known on this date.</p>
    </div>;
}
