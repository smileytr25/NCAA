// Pivot, flat: Courtside's original courtside-scout character. A basketball with a
// broadcast headset; mood changes only the eyes and mouth so it stays calm.
const MOUTHS = {
    idle: "M25 39 Q32 44 39 39",
    working: "M27 40 Q32 42 37 40",
    done: "M24 38 Q32 47 40 38",
    concerned: "M26 42 Q32 38 38 42",
};

/** Flat 2D Pivot: the fallback when WebGL is unavailable. */
export default function PivotFlat({ mood = "idle", size = 44, className = "" }) {
    const working = mood === "working";
    return <svg viewBox="0 0 64 64" width={size} height={size} aria-hidden="true" className={`pivot-mascot ${working ? "pivot-working" : ""} ${className}`}>
        <circle cx="32" cy="34" r="22" fill="#d9772f" />
        <circle cx="32" cy="34" r="22" fill="url(#pivot-shine)" />
        <defs><radialGradient id="pivot-shine" cx="0.35" cy="0.3" r="0.8"><stop offset="0" stopColor="#fff" stopOpacity="0.28" /><stop offset="0.6" stopColor="#fff" stopOpacity="0" /></radialGradient></defs>
        <g fill="none" stroke="#5a2a0c" strokeWidth="1.6" strokeLinecap="round" opacity="0.75">
            <path d="M10 34 H54" /><path d="M32 12 V56" />
            <path d="M16.5 18.5 Q26 34 16.5 49.5" /><path d="M47.5 18.5 Q38 34 47.5 49.5" />
        </g>
        {/* Headset band, ear cups and mic boom */}
        <path d="M11 30 Q12 7 32 7 Q52 7 53 30" fill="none" stroke="#2b2f36" strokeWidth="3.2" strokeLinecap="round" />
        <rect x="6.5" y="27" width="7" height="12" rx="3.5" fill="#2b2f36" />
        <rect x="50.5" y="27" width="7" height="12" rx="3.5" fill="#2b2f36" />
        <path d="M10 38 Q12 48 22 47" fill="none" stroke="#2b2f36" strokeWidth="2" strokeLinecap="round" />
        <circle cx="23" cy="47" r="2.4" fill="#2b2f36" />
        {/* Face */}
        <g fill="#1b1206">
            {mood === "done"
                ? <><path d="M22 31 Q25 28 28 31" stroke="#1b1206" strokeWidth="2.2" fill="none" strokeLinecap="round" /><path d="M36 31 Q39 28 42 31" stroke="#1b1206" strokeWidth="2.2" fill="none" strokeLinecap="round" /></>
                : <><rect className="pivot-eye" x="22.5" y={working ? 27 : 28} width="4.5" height="6" rx="2.25" /><rect className="pivot-eye" x="37" y={working ? 27 : 28} width="4.5" height="6" rx="2.25" /></>}
        </g>
        <path d={MOUTHS[mood] || MOUTHS.idle} fill="none" stroke="#1b1206" strokeWidth="2.2" strokeLinecap="round" />
    </svg>;
}
