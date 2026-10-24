const base = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");

export async function getData(path, params = {}, signal) {
    const url = new URL(`${base}${path}`, window.location.origin);
    Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, value);
    });
    const response = await fetch(url, { signal });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return data;
}

export function formatNumber(value, digits = 1) {
    if (value === null || value === undefined || value === "") return "—";
    const number = Number(value);
    return Number.isFinite(number) ? number.toFixed(digits) : "—";
}

export function formatDate(value) {
    if (!value) return "—";
    const text = String(value);
    const date = new Date(`${text.slice(0, 10)}T12:00:00`);
    if (!Number.isFinite(date.getTime())) return text;
    return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" }).format(date);
}
