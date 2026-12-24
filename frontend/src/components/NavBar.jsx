import { useContext, useEffect, useRef, useState } from "react";
import { ThemeContext } from "../context/theme";
import { createPortal } from "react-dom";
import { NavLink } from "react-router-dom";
import { ArrowLeftRight, BarChart3, Binoculars, Bookmark, CalendarDays, ChevronDown, House, LayoutGrid, ListOrdered, Menu, PanelLeftClose, PanelLeftOpen, NotebookPen, Settings, Shield, Target, Trophy, Users, X, BookOpen } from "lucide-react";
import { NAV_LINKS, PRIMARY_NAV, SECONDARY_NAV } from "../config/navigation";
import { PivotLauncher } from "./companion/Companion";
import QuickFind from "./QuickFind";
import TimepointSelector from "./TimepointSelector";
import { useTimepoint } from "../hooks/useTimepoint";
import { formatDate } from "../lib/api";
import EspnUpdateTimer from "./EspnUpdateTimer";
import { IconButton } from "./ui/Button";
import { usePopover } from "./ui/usePopover";

const ICONS = {
    "/": House, "/today": CalendarDays, "/teams": Shield, "/players": Users, "/stats": BarChart3,
    "/timeline": CalendarDays, "/rankings": ListOrdered, "/bracketology": Trophy, "/march-lab": NotebookPen, "/conferences": LayoutGrid,
    "/matchup": ArrowLeftRight, "/scouting": Binoculars, "/watchlists": Bookmark, "/booklet": BookOpen, "/model-evaluation": Target, "/settings": Settings,
};

function shortDate(value) {
    if (!value) return "Today";
    const date = new Date(`${value.slice(0, 10)}T12:00:00`);
    return Number.isFinite(date.getTime()) ? new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" }).format(date) : value;
}

const groups = [
    ["Courtside", ["/", "/today", "/teams", "/players"]],
    ["Season", ["/timeline", "/stats", "/rankings", "/conferences", "/bracketology", "/march-lab"]],
    ["Research", ["/matchup", "/scouting", "/watchlists", "/booklet", "/model-evaluation"]],
];
const labels = new Map(NAV_LINKS.map(([label,to])=>[to,label]));

function Rail() {
    const [compact,setCompact] = useState(() => {
        try { return localStorage.getItem("court-rail") === "compact"; } catch { return false; }
    });
    const Toggle = compact ? PanelLeftOpen : PanelLeftClose;
    function toggle() {
        setCompact(!compact);
        try { localStorage.setItem("court-rail",compact ? "wide" : "compact"); } catch { /* Session only. */ }
    }
    return <nav aria-label="Main navigation" className="court-rail" data-compact={compact}>
        <div className="rail-scroll">
            {groups.map(([label,links]) => <div key={label} className="rail-group">
                <p>{label}</p>
                {links.map(to => {
                    const name = labels.get(to);
                    const Icon = ICONS[to];
                    return <NavLink key={to} to={to} end={to==="/"} title={name} aria-label={name}>
                        <Icon size={17} strokeWidth={1.8}/><span>{name}</span>
                    </NavLink>;
                })}
            </div>)}
        </div>
        <button className="rail-toggle" onClick={toggle} aria-label={compact ? "Expand navigation" : "Collapse navigation"}>
            <Toggle size={17}/><span>Collapse</span>
        </button>
    </nav>;
}

function ViewingContext() {
    const { season, asOf } = useTimepoint();
    const popoverRef = useRef(null);
    const popover = usePopover(popoverRef);
    return <div ref={popoverRef} className="relative">
        <button type="button" aria-expanded={popover.open} aria-haspopup="dialog" aria-label={`Viewing ${season || "season"} through ${asOf ? formatDate(asOf) : "today"}. Change season or date`} onClick={popover.toggle} className={`flex h-8 items-center gap-2 rounded-full pl-3 pr-2.5 text-[13px] font-medium transition-colors ${popover.open ? "bg-white/[0.12] text-slate-100" : "bg-white/[0.07] text-slate-200 hover:bg-white/[0.11]"}`}>
            <CalendarDays aria-hidden="true" size={15} strokeWidth={1.9} className="text-slate-400" />
            <span className="tabular-nums">{season || "Season"}</span>
            <span aria-hidden="true" className="hidden h-3 w-px bg-white/15 sm:block" />
            <span className="hidden tabular-nums text-slate-400 sm:inline">{shortDate(asOf)}</span>
            <ChevronDown aria-hidden="true" size={14} strokeWidth={2.2} className={`text-slate-500 transition-transform duration-200 ${popover.open ? "rotate-180" : ""}`} />
        </button>
        {popover.open && <div role="dialog" aria-label="Viewing context" className="popover right-0 top-[calc(100%+8px)] w-[min(20rem,calc(100vw-2rem))] p-4">
            <p className="text-[15px] font-semibold text-slate-100">Viewing context</p>
            <p className="mb-4 mt-1 text-[13px] leading-5 text-slate-400">Travel back to any day of a season.</p>
            <TimepointSelector />
        </div>}
    </div>;
}

export default function NavBar() {
    const [menuOpen, setMenuOpen] = useState(false);
    const [scrolled, setScrolled] = useState(false);
    const { favoriteTeam } = useContext(ThemeContext);
    const triggerRef = useRef(null);
    const drawerRef = useRef(null);

    useEffect(() => {
        const onScroll = () => setScrolled(window.scrollY > 4);
        onScroll();
        window.addEventListener("scroll", onScroll, { passive: true });
        return () => window.removeEventListener("scroll", onScroll);
    }, []);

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
            const controls = [...drawerRef.current.querySelectorAll("a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), [tabindex='0']")];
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

    const drawerLink = ([label, to]) => {
        const Icon = ICONS[to];
        return <NavLink key={to} to={to} end={to === "/"} onClick={() => setMenuOpen(false)} className={({ isActive }) => `flex h-11 items-center gap-3 rounded-xl px-3 text-[15px] font-medium transition-colors ${isActive ? "bg-white/[0.08] text-slate-100" : "text-slate-300 hover:bg-white/[0.05] hover:text-slate-100"}`}>
            {({ isActive }) => <><Icon aria-hidden="true" size={18} strokeWidth={1.9} className={isActive ? "text-accent" : "text-slate-500"} />{label}</>}
        </NavLink>;
    };

    return (
        <>
        <Rail />
        <header className="app-header" data-scrolled={scrolled}>
            <nav className="mx-auto flex h-14 max-w-[1440px] items-center gap-1 px-3 sm:px-5 lg:px-8" aria-label="Courtside tools">
                <IconButton ref={triggerRef} icon={Menu} label="Open navigation menu" aria-controls="navigation-drawer" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)} className="lg:hidden" />
                <NavLink to="/" aria-label="Courtside home" className="court-brand mr-3 flex h-9 items-center rounded-lg px-1.5 text-[17px] font-semibold tracking-[-0.02em] text-slate-100 lg:-ml-1.5">{favoriteTeam?.logo ? <img src={favoriteTeam.logo} alt="" className="mr-2 h-7 w-7 object-contain" /> : <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true" className="mr-2 text-accent" fill="currentColor"><circle cx="16" cy="16" r="15"/><path stroke="var(--color-on-accent)" strokeWidth="2" fill="none" transform="rotate(-38 16 16)" d="M16 1v30M1 16h30M6 5q12 11 0 22M26 5q-12 11 0 22"/></svg>}Courtside</NavLink>
                <QuickFind icons={ICONS} />
                <div className="ml-auto flex items-center gap-1.5">
                    <EspnUpdateTimer className="mr-2 hidden md:flex" />
                    <ViewingContext />
                    <PivotLauncher />
                    <IconButton as={NavLink} to="/settings" icon={Settings} label="Settings" />
                </div>
                {createPortal(
                    <div className="navigation-overlay" data-open={menuOpen} aria-hidden={!menuOpen} inert={!menuOpen}>
                        <div className="navigation-backdrop" onClick={() => setMenuOpen(false)} />
                        <aside ref={drawerRef} id="navigation-drawer" role="dialog" aria-modal="true" aria-labelledby="navigation-title" className="navigation-drawer flex flex-col">
                            <div className="flex h-14 shrink-0 items-center justify-between pl-5 pr-2">
                                <span id="navigation-title" className="text-[17px] font-semibold tracking-[-0.02em] text-slate-100">Courtside</span>
                                <IconButton icon={X} label="Close navigation menu" onClick={() => setMenuOpen(false)} />
                            </div>
                            <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-6">
                                <nav aria-label="Site pages" className="grid gap-0.5">{[["Home", "/"], ...PRIMARY_NAV].map(drawerLink)}</nav>
                                <p className="mb-1 mt-5 px-3 text-[13px] font-medium text-slate-500">More</p>
                                <nav aria-label="More pages" className="grid gap-0.5">{SECONDARY_NAV.map(drawerLink)}</nav>
                                <div className="mx-3 mt-6 border-t border-line pt-5">
                                    <p className="mb-4 text-[15px] font-semibold text-slate-100">Viewing context</p>
                                    <TimepointSelector />
                                </div>
                            </div>
                        </aside>
                    </div>, document.body,
                )}
            </nav>
        </header>
        </>
    );
}
