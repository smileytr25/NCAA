/** A single statistic. Place several inside a StatGrid to read as one panel. */
export default function Metric({ label, value, detail, tone }) {
    return <div className="stat">
        <p className="stat-label">{label}</p>
        <p className="stat-value" style={tone ? { color: tone } : undefined}>{value ?? "—"}</p>
        {detail && <p className="stat-detail">{detail}</p>}
    </div>;
}

export function StatGrid({ className = "grid-cols-2 lg:grid-cols-4", children }) {
    return <div className={`stat-grid ${className}`}>{children}</div>;
}
