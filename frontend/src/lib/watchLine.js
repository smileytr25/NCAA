/** "Watch: ESPN+ (streaming), ACC Network (TV) · tip 7:00 PM ET · Venue" from the ESPN listing. */
export function watchLine(watch) {
    if (!watch) return null;
    const outlets = (watch.broadcasts || []).map((b) => `${b.name}${b.type ? ` (${String(b.type).toLowerCase()})` : ""}`);
    let tip = null;
    if (watch.scheduled_at) {
        const moment = new Date(String(watch.scheduled_at).replace(/Z$/, "+00:00"));
        if (!Number.isNaN(moment.getTime())) tip = `tip ${moment.toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" })} ET`;
    }
    const parts = [outlets.length ? `Watch: ${outlets.join(", ")}` : "TV / stream not listed", tip, watch.venue_name].filter(Boolean);
    return parts.join(" · ");
}
