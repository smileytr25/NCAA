export default function KenPomBadge({ game }) {
    const teams = ["away", "home"].filter((side) => {
        const rank = Number(game[`${side}_kenpom_rank`]);
        return Number.isInteger(rank) && rank >= 1 && rank <= 100;
    }).map((side) => `${game[`${side}_team`]} #${game[`${side}_kenpom_rank`]}`);
    if (!teams.length) return null;
    return <span title={`${teams.join(" · ")} · KenPom snapshot ${game.kenpom_date || "unavailable"}`} className="inline-flex rounded-full border border-accent/25 bg-accent/10 px-2.5 py-1 text-[10px] font-semibold tracking-wide text-accent">KenPom Top 100 · {teams.join(" · ")}</span>;
}
