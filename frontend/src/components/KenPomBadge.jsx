export default function KenPomBadge({ game }) {
    const teams = ["away", "home"].filter((side) => {
        const rank = Number(game[`${side}_kenpom_rank`]);
        return Number.isInteger(rank) && rank >= 1 && rank <= 100;
    }).map((side) => `${game[`${side}_team`]} #${game[`${side}_kenpom_rank`]}`);
    if (!teams.length) return null;
    return <span title={`${teams.join(" · ")} · KenPom snapshot ${game.kenpom_date || "unavailable"}`} className="inline-flex rounded-full border border-[#e4ba73]/25 bg-[#e4ba73]/10 px-2.5 py-1 text-[10px] font-semibold tracking-wide text-[#e4ba73]">KenPom Top 100 · {teams.join(" · ")}</span>;
}
