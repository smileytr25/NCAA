export function arizonaToday(now = new Date()) {
    const parts = new Intl.DateTimeFormat("en-US", {
        timeZone: "America/Phoenix", year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(now);
    const part = (type) => parts.find((item) => item.type === type).value;
    return `${part("year")}-${part("month")}-${part("day")}`;
}

export function seasonForDate(value) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value || "")) return "";
    const parsed = new Date(`${value}T12:00:00Z`);
    if (!Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) return "";
    const [year, month] = value.split("-").map(Number);
    const startYear = month >= 10 ? year : year - 1;
    return `${startYear}-${String(startYear + 1).slice(-2)}`;
}

export function resolveTimepoint({ today, requestedDate, requestedSeason, dates, seasons, defaults }) {
    const currentSeason = seasonForDate(today);
    const availableSeasons = [...new Set([currentSeason, ...seasons, ...dates.map(seasonForDate)])].filter(Boolean).sort().reverse();
    const dateSeason = seasonForDate(requestedDate);
    const season = availableSeasons.includes(requestedSeason) ? requestedSeason
        : availableSeasons.includes(dateSeason) ? dateSeason : currentSeason;
    const seasonDates = [...new Set([...dates, ...(season === currentSeason ? [today] : [])])]
        .filter((value) => seasonForDate(value) === season).sort().reverse();
    const asOf = dateSeason === season ? requestedDate
        : season === currentSeason ? today : defaults[season] || seasonDates[0] || `${season.slice(0, 4)}-10-01`;
    return { season, asOf, seasons: availableSeasons, seasonDates };
}
