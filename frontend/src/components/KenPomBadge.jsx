export default function KenPomBadge({ game, className = "" }) {
    const teams = ["away", "home"].filter((side) => {
        const rank = Number(game[`${side}_kenpom_rank`]);
        return Number.isInteger(rank) && rank >= 1 && rank <= 100;
    }).map((side) => `${game[`${side}_team`]} #${game[`${side}_kenpom_rank`]}`);
    if (!teams.length) return null;
    return <p title={`${teams.join(" · ")} · KenPom snapshot ${game.kenpom_date || "unavailable"}`} className={`truncate text-[12px] leading-5 text-slate-500 ${className}`}><span className="font-medium text-slate-400">KenPom top 100</span> · {teams.join(" · ")}</p>;
}
