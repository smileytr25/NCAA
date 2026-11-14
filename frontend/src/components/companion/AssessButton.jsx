import { Sparkles } from "lucide-react";
import { useCompanion } from "../../context/CompanionContext";

// Opens Pivot for one finished game. The server looks up every fact itself.
export default function AssessButton({ game, className = "" }) {
    const companion = useCompanion();
    const final = game?.away_points != null && game?.home_points != null;
    if (!companion || !game?.gameid || !final) return null;
    return <button type="button" onClick={() => companion.assessGame(game)} className={`btn btn-accent-ghost btn-sm ${className}`}
        title="Start an AI postgame assessment built from this game’s data">
        <Sparkles aria-hidden="true" size={14} />Assess with Pivot
    </button>;
}
