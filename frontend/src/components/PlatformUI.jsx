import { useState } from "react";
import { Link } from "react-router-dom";
import NavBar from "./NavBar";
import SiteFooter from "./SiteFooter";
import { formatDate } from "../lib/api";

export function PageShell({ children }) {
    return (
        <div className="min-h-screen bg-[#0c111b] text-slate-100">
            <NavBar />
            <main className="mx-auto w-full max-w-7xl px-5 pb-20 pt-10 sm:px-8 sm:pt-14">{children}</main>
            <SiteFooter />
        </div>
    );
}

export function PageHeading({ eyebrow, title, description, action }) {
    return (
        <div className="mb-9 flex flex-col justify-between gap-5 border-b border-white/10 pb-7 md:flex-row md:items-end">
            <div>
                {eyebrow && <p className="mb-3 text-xs font-semibold uppercase tracking-[0.22em] text-[#e4ba73]">{eyebrow}</p>}
                <h1 className="text-4xl font-semibold tracking-tight text-white sm:text-5xl">{title}</h1>
                {description && <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-400 sm:text-base">{description}</p>}
            </div>
            {action}
        </div>
    );
}

export function SectionHeading({ title, caption, link, linkText = "View all" }) {
    return (
        <div className="mb-4 flex items-end justify-between gap-4">
            <div>
                <h2 className="text-xl font-semibold tracking-tight text-white">{title}</h2>
                {caption && <p className="mt-1 text-sm text-slate-500">{caption}</p>}
            </div>
            {link && <Link className="shrink-0 text-sm font-medium text-[#e4ba73] hover:text-[#f8d49a]" to={link}>{linkText} →</Link>}
        </div>
    );
}

export function DataState({ loading, error, empty, children }) {
    if (loading) return <div className="rounded-xl border border-white/10 bg-white/[0.03] px-5 py-12 text-center text-sm text-slate-400">Loading data…</div>;
    if (error) return <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/5 px-5 py-8 text-sm text-rose-200">{error}</div>;
    if (empty) return <div className="rounded-xl border border-white/10 bg-white/[0.03] px-5 py-10 text-center text-sm text-slate-400">{empty}</div>;
    return children;
}

export function TeamMark({ name, src, size = "h-10 w-10" }) {
    return src ? (
        <img src={src} alt="" className={`${size} shrink-0 object-contain`} loading="lazy" />
    ) : (
        <span aria-hidden="true" className={`${size} flex shrink-0 items-center justify-center rounded-full border border-white/10 bg-white/5 text-xs font-bold text-slate-400`}>
            {name?.slice(0, 2).toUpperCase() || "—"}
        </span>
    );
}

export function PlayerPortrait({ name, src, size = "h-12 w-12" }) {
    const [failedUrl, setFailedUrl] = useState(null);
    return src && failedUrl !== src ? (
        <img src={src} alt="" className={`${size} shrink-0 rounded-full bg-white/5 object-cover`} loading="lazy" onError={() => setFailedUrl(src)} />
    ) : (
        <span aria-hidden="true" className={`${size} flex shrink-0 items-center justify-center rounded-full bg-white/10 text-xs font-semibold text-slate-300`}>{name?.slice(0, 2).toUpperCase()}</span>
    );
}

export function Metric({ label, value, detail }) {
    return (
        <div className="rounded-xl border border-white/10 bg-[#141c2a] p-5">
            <p className="text-xs font-medium uppercase tracking-[0.15em] text-slate-500">{label}</p>
            <p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-white">{value ?? "—"}</p>
            {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
        </div>
    );
}

export function GameSummary({ game }) {
    const played = game.home_points !== null && game.home_points !== undefined;
    const pastWithoutResult = !played && game.date && String(game.date).slice(0, 10) < new Date().toISOString().slice(0, 10);
    const inner = (
        <div className="rounded-xl border border-white/10 bg-[#141c2a] p-4 transition hover:border-[#e4ba73]/50">
            <div className="mb-4 flex justify-between text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
                <span>{played ? "Final" : pastWithoutResult ? "Result unavailable" : "On calendar"}</span>
                <span>{formatDate(game.date)}</span>
            </div>
            {[["away", game.away_team], ["home", game.home_team]].map(([side, team]) => (
                <div key={side} className="mt-2 flex min-w-0 items-center gap-3">
                    <TeamMark name={team} src={game[`${side}_logo`]} size="h-8 w-8" />
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-200">
                        {game[`${side}_rank`] ? <span className="mr-1 text-[#e4ba73]">#{game[`${side}_rank`]}</span> : null}{team}
                    </span>
                    <span className="text-lg font-semibold tabular-nums text-white">{game[`${side}_points`] ?? "—"}</span>
                </div>
            ))}
        </div>
    );
    return played && game.gameid ? <Link to={`/games/${encodeURIComponent(game.gameid)}`} className="block">{inner}</Link> : inner;
}
