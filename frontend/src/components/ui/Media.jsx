import { useState } from "react";

export function TeamMark({ name, src, size = "h-10 w-10" }) {
    const [failedUrl, setFailedUrl] = useState(null);
    return src && failedUrl !== src ? <img src={src} alt="" className={`${size} shrink-0 object-contain`} loading="lazy" onError={() => setFailedUrl(src)} /> : <span aria-hidden="true" className={`${size} flex shrink-0 items-center justify-center rounded-full border border-white/10 bg-white/5 text-xs font-bold text-slate-400`}>{name?.slice(0, 2).toUpperCase() || "—"}</span>;
}

export function PlayerPortrait({ name, src, size = "h-12 w-12" }) {
    const [failedUrl, setFailedUrl] = useState(null);
    return src && failedUrl !== src ? <img src={src} alt="" className={`${size} shrink-0 rounded-full bg-white/5 object-cover`} loading="lazy" onError={() => setFailedUrl(src)} /> : <span aria-hidden="true" className={`${size} flex shrink-0 items-center justify-center rounded-full bg-white/10 text-xs font-semibold text-slate-300`}>{name?.slice(0, 2).toUpperCase()}</span>;
}
