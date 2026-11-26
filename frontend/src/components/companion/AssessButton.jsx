import { MessageCircleQuestion } from "lucide-react";
import { useCompanion } from "../../context/CompanionContext";

// Opens Pivot on one finished game to ask questions about it. Pivot answers read-only from the game's own data.
export default function AssessButton({ game, className = "" }) {
    const companion = useCompanion();
    const final = game?.away_points != null && game?.home_points != null;
    if (!companion || !game?.gameid || !final) return null;
    return <button type="button" onClick={() => companion.openGame(game)} className={`btn btn-accent-ghost btn-sm ${className}`}
        title="Ask Pivot questions about this game. Answers come from the game’s own data.">
        <MessageCircleQuestion aria-hidden="true" size={14} />Ask Pivot
    </button>;
}
