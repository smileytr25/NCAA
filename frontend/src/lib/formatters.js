export function formatNumber(value, digits = 1) {
    if (value === null || value === undefined || value === "") return "—";
    const number = Number(value);
    return Number.isFinite(number) ? number.toFixed(digits) : "—";
}

export function formatDate(value) {
    if (!value) return "—";
    const text = String(value);
    const date = new Date(text.slice(0, 10) + "T12:00:00");
    if (!Number.isFinite(date.getTime())) return text;
    return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" }).format(date);
}

export function formatGameTime(value) {
    if (!value) return "Time unavailable";
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) return "Time unavailable";
    return new Intl.DateTimeFormat("en-US", {
        timeZone: "America/Phoenix", hour: "numeric", minute: "2-digit", timeZoneName: "short",
    }).format(date);
}

export function formatShortDate(value) {
    if (!value) return "—";
    const date = new Date(String(value).slice(0, 10) + "T12:00:00");
    if (!Number.isFinite(date.getTime())) return String(value);
    return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" }).format(date);
}

/** Short date of a tip-off timestamp in the same zone formatGameTime uses, so date and time agree. */
export function formatGameDate(value) {
    const date = new Date(value);
    if (!value || !Number.isFinite(date.getTime())) return null;
    return new Intl.DateTimeFormat("en-US", { timeZone: "America/Phoenix", month: "short", day: "numeric" }).format(date);
}
