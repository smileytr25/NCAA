import GameCard from "../GameCard";

export default function GameSummary({ game, watchlistAction }) {
    return <GameCard gamePayload={game} watchlistAction={watchlistAction} fluid />;
}
