import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { NavLink } from "react-router-dom";
import { NAV_LINKS } from "../config/navigation";
import TimepointSelector from "./TimepointSelector";
import { useTimepoint } from "../hooks/useTimepoint";
import { formatDate } from "../lib/api";
import EspnUpdateTimer from "./EspnUpdateTimer";

export default function NavBar() {
    const [menuOpen, setMenuOpen] = useState(false);
    const { season, asOf } = useTimepoint();
    const triggerRef = useRef(null);
    const drawerRef = useRef(null);

    useEffect(() => {
        if (!menuOpen) return;
        const trigger = triggerRef.current;
        const previousOverflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        drawerRef.current?.querySelector("button")?.focus({ preventScroll: true });

        const handleKeyDown = (event) => {
            if (event.key === "Escape") {
                event.preventDefault();
                setMenuOpen(false);
            }
            if (event.key !== "Tab") return;
            const controls = [...drawerRef.current.querySelectorAll("a[href], button:not(:disabled), input:not(:disabled), [tabindex='0']")];
            const first = controls[0];
            const last = controls[controls.length - 1];
            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last?.focus();
            } else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first?.focus();
            }
        };
        document.addEventListener("keydown", handleKeyDown);
        return () => {
            document.body.style.overflow = previousOverflow;
            document.removeEventListener("keydown", handleKeyDown);
            trigger?.focus({ preventScroll: true });
        };
    }, [menuOpen]);

    const links = NAV_LINKS.map(([label, to]) => (
        <NavLink key={to} to={to} end={to === "/"} onClick={() => setMenuOpen(false)} className={({ isActive }) => `rounded-lg px-3 py-2.5 font-medium transition-colors focus-visible:outline-2 focus-visible:outline-accent ${isActive ? "bg-accent/10 text-accent" : "text-slate-300 hover:bg-white/5 hover:text-white"}`}>{label}</NavLink>
    ));

    return (
        <header className="sticky top-0 z-40 border-b border-white/10 bg-canvas/95 backdrop-blur-md">
            <nav className="mx-auto flex max-w-7xl items-center gap-3 px-5 py-4 sm:px-8" aria-label="Main navigation">
                <button ref={triggerRef} type="button" aria-label="Open navigation menu" aria-controls="navigation-drawer" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-white/15 bg-surface text-white transition-colors hover:border-accent/60 focus-visible:outline-2 focus-visible:outline-accent">
                    <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
                </button>
                <NavLink to="/" aria-label="Courtside home" onClick={() => setMenuOpen(false)} className="flex items-center gap-2 text-base font-black tracking-tight text-white">
                    <span className="flex h-8 w-8 items-center justify-center rounded-md bg-accent text-on-accent">N</span>
                    <span className="hidden min-[380px]:inline">COURTSIDE<span className="text-accent">.</span></span>
                </NavLink>
                <button type="button" onClick={() => setMenuOpen(true)} aria-label="Change season or date" className="ml-auto flex min-w-0 flex-col items-end gap-1 rounded-lg px-2 py-1 text-right text-[10px] text-slate-400 sm:text-xs"><span className="font-semibold text-accent">{season}</span><span className="hidden sm:block">Through {asOf ? formatDate(asOf) : "today"} · Change</span></button>
                <NavLink to="/settings" aria-label="Settings" title="Settings" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-white/10 text-slate-400 hover:border-accent/50 hover:text-accent"><svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d="m9 3-1 3-3 1-2 3 2 2-1 3 3 2 1 3h4l1-3 3-1 2-3-2-2 1-3-3-2-1-3Z" /><circle cx="10.5" cy="11.5" r="3" /></svg></NavLink>
                {createPortal(
                    <div className="navigation-overlay" data-open={menuOpen} aria-hidden={!menuOpen} inert={!menuOpen}>
                        <div className="navigation-backdrop" onClick={() => setMenuOpen(false)} />
                        <aside ref={drawerRef} id="navigation-drawer" role="dialog" aria-modal="true" aria-labelledby="navigation-title" className="navigation-drawer flex flex-col border-r border-white/10 bg-canvas">
                            <div className="flex shrink-0 items-center justify-between border-b border-white/10 px-5 py-4">
                                <span id="navigation-title" className="text-sm font-semibold tracking-wide text-white">Courtside</span>
                                <button type="button" aria-label="Close navigation menu" onClick={() => setMenuOpen(false)} className="flex h-11 w-11 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-white/5 hover:text-white focus-visible:outline-2 focus-visible:outline-accent">
                                    <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><path d="m6 6 12 12M6 18 18 6" /></svg>
                                </button>
                            </div>
                            <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pb-8">
                                <nav aria-label="Site pages" className="grid gap-1 py-5 text-base">{links}</nav>
                                <div className="border-t border-white/10 pt-5">
                                    <p className="mb-4 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500">Viewing context</p>
                                    <TimepointSelector stacked />
                                </div>
                            </div>
                        </aside>
                    </div>, document.body,
                )}
            </nav>
            <EspnUpdateTimer />
        </header>
    );
}
