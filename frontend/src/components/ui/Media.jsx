import { useState } from "react";

function initials(name) {
    return (name || "").split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase() || "—";
}

export function TeamMark({ name, src, size = "h-10 w-10" }) {
    const [failedUrl, setFailedUrl] = useState(null);
    return src && failedUrl !== src
        ? <img src={src} alt="" className={`${size} shrink-0 object-contain`} loading="lazy" onError={() => setFailedUrl(src)} />
        : <span aria-hidden="true" className={`${size} flex shrink-0 items-center justify-center rounded-full bg-white/[0.07] text-[11px] font-semibold text-slate-400`}>{initials(name)}</span>;
}

export function PlayerPortrait({ name, src, size = "h-12 w-12" }) {
    const [failedUrl, setFailedUrl] = useState(null);
    return src && failedUrl !== src
        ? <img src={src} alt="" className={`${size} shrink-0 rounded-full bg-white/[0.06] object-cover`} loading="lazy" onError={() => setFailedUrl(src)} />
        : <span aria-hidden="true" className={`${size} flex shrink-0 items-center justify-center rounded-full bg-white/[0.08] text-[11px] font-semibold text-slate-300`}>{initials(name)}</span>;
}
