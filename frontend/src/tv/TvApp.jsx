/**
 * Courtside on the TV: its own screens built for a remote and a couch, over the same API and data as the desktop
 * app. Loaded instead of the desktop App only inside the Google TV app (see lib/tvRemote and tv/ at the repo root).
 *
 * - Always "today": no rewinding the season here, so the timepoint is fixed to today's date (and moves at midnight).
 * - Live scores: polls the server's ESPN sync like the desktop header does, and tells every live view to refresh.
 * - Focus: each screen focuses its first tile when it opens, and Back returns focus to the tile you left from.
 */
import { useEffect, useRef, useState } from "react";
import { BrowserRouter, Route, Routes, useLocation, useNavigationType, NavLink } from "react-router-dom";
import { CalendarDays, House, ListOrdered, NotebookPen, Settings as SettingsIcon, Shield, Trophy } from "lucide-react";
import "./tv.css";
import { TimepointContext } from "../context/timepoint";
import { TeamColorsProvider } from "../context/TeamColorsContext";
import { useEspnSync, useToday, useTodayTimepoint } from "./live";
import { reveal } from "../lib/tvRemote";
import Home from "./screens/Home";
import Games from "./screens/Games";
import Game from "./screens/Game";
import Rankings from "./screens/Rankings";
import Forecast from "./screens/Forecast";
import MarchLab from "./screens/MarchLab";
import { useApi } from "../hooks/useApi";
import { nativeNotebook } from "./native";
import Teams from "./screens/Teams";
import Team from "./screens/Team";
import Settings from "./screens/Settings";
import { Message, TvLink } from "./ui";

const NAV = [
    ["/", House, "Home"],
    ["/games", CalendarDays, "Games"],
    ["/rankings", ListOrdered, "Rankings"],
    ["/forecast", Trophy, "Season Forecast"],
    ["/teams", Shield, "Teams"],
];

/** Scale the 960px-wide layout to TVs that lay pages out wider or narrower (most 1080p Google TVs are 960). */
function useTvScale() {
    useEffect(() => {
        const fit = () => {
            const ratio = window.innerWidth / 960;
            document.documentElement.style.zoom = Math.abs(ratio - 1) > 0.08 ? String(ratio) : "";
        };
        fit();
        window.addEventListener("resize", fit);
        return () => window.removeEventListener("resize", fit);
    }, []);
}

/** The time, top right, while the screen is scrolled to the top (below that it would sit over the content). */
function Clock() {
    const [now, setNow] = useState(() => new Date());
    const [top, setTop] = useState(true);
    useEffect(() => {
        const timer = setInterval(() => setNow(new Date()), 15000);
        const scrolled = () => setTop(window.scrollY < 24);
        window.addEventListener("scroll", scrolled, { passive: true });
        return () => { clearInterval(timer); window.removeEventListener("scroll", scrolled); };
    }, []);
    return <div className="tv-clock" aria-hidden="true" style={{ opacity: top ? 1 : 0, transition: "opacity 200ms" }}>{new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit" }).format(now)}</div>;
}

function Rail() {
    const { pathname } = useLocation();
    // March Lab's saved games: from the Mac's server, or the copy the TV app keeps for when the Mac is off.
    const { data: notebook } = useApi("/march/notebook");
    const [onTv] = useState(() => Object.keys(nativeNotebook()?.entries || {}).length > 0);
    const nav = notebook || onTv ? [...NAV.slice(0, 4), ["/march-lab", NotebookPen, "March Lab"], ...NAV.slice(4)] : NAV;
    const current = (path) => (path === "/" ? pathname === "/" : pathname.startsWith(path));
    return <nav className="tv-rail" aria-label="Courtside" data-focus-group data-focus-entry='[aria-current="page"]'>
        <div className="tv-rail-brand">
            <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true" className="flex-none">
                <circle cx="13" cy="13" r="12" fill="#ff8a3d" />
                <path d="M13 1v24M1 13h24M5 4.5c4 4.5 4 12.5 0 17M21 4.5c-4 4.5-4 12.5 0 17" stroke="#141417" strokeWidth="1.6" fill="none" />
            </svg>
            <span>Courtside</span>
        </div>
        {nav.map(([path, Icon, label]) => <NavLink key={path} to={path} end={path === "/"} className="tv-rail-link tv-focusable" data-focus-key={`rail:${path}`}
            aria-current={current(path) ? "page" : undefined}>
            <Icon aria-hidden="true" size={22} strokeWidth={2} /><span>{label}</span>
        </NavLink>)}
        <div className="tv-rail-spacer" />
        <NavLink to="/settings" className="tv-rail-link tv-focusable" data-focus-key="rail:/settings" aria-current={pathname === "/settings" ? "page" : undefined}>
            <SettingsIcon aria-hidden="true" size={22} strokeWidth={2} /><span>Settings</span>
        </NavLink>
    </nav>;
}

/**
 * Puts focus somewhere sensible on every screen change: back where you were (Back), else the screen's chosen
 * first stop (``data-autofocus``), else its first tile. Waits for data, since tiles appear as it loads.
 */
function FocusKeeper() {
    const location = useLocation();
    const navigation = useNavigationType();
    const saved = useRef(new Map());

    useEffect(() => {
        const remember = (event) => {
            const key = event.target?.closest?.("[data-focus-key]")?.dataset.focusKey;
            if (key && !event.target.closest(".tv-rail")) saved.current.set(location.key, key);
        };
        document.addEventListener("focusin", remember);
        return () => document.removeEventListener("focusin", remember);
    }, [location.key]);

    useEffect(() => {
        if (navigation !== "POP") window.scrollTo({ top: 0, left: 0, behavior: "instant" });
        const wanted = navigation === "POP" ? saved.current.get(location.key) : null;
        const main = () => document.querySelector(".tv-main");
        const settled = () => {
            const active = document.activeElement;
            return active && active !== document.body && main()?.contains(active);
        };
        const tryFocus = (final) => {
            if (settled()) return true;
            const root = main();
            if (!root) return false;
            const target = (wanted && [...root.querySelectorAll("[data-focus-key]")].find((element) => element.dataset.focusKey === wanted))
                || (final || !wanted ? root.querySelector("[data-autofocus]") || root.querySelector(".tv-focusable") : null);
            if (!target) return false;
            target.focus({ preventScroll: true });
            reveal(target);
            return true;
        };
        // Choosing a screen on the rail moves into it.
        if (document.activeElement?.closest?.(".tv-rail")) document.activeElement.blur();
        // While the screen still shows placeholders, its first stop may not exist yet: settling on whatever has
        // loaded (Home's Top 25 arrives before today's games) would drop focus halfway down the page.
        let tries = 0;
        const timer = setInterval(() => {
            tries += 1;
            const loading = Boolean(main()?.querySelector(".tv-skeleton"));
            if ((loading && tries < 125) || !(tryFocus(tries > 25 && !loading) || tries > 125)) return;
            clearInterval(timer);
        }, 80);
        return () => clearInterval(timer);
    }, [location.key, navigation]);
    return null;
}

function NotFound() {
    return <Message title="This screen isn’t on the TV" action={<TvLink to="/" className="tv-button tv-primary" autoFocus>Go home</TvLink>}>
        Courtside on the TV has the games, rankings, and teams. The rest is on the Mac.
    </Message>;
}

export default function TvApp() {
    const today = useToday();
    useEspnSync();
    useTvScale();
    const timepoint = useTodayTimepoint(today);
    return <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "")}>
        <TimepointContext.Provider value={timepoint}>
            <TeamColorsProvider>
                <Rail />
                <Clock />
                <FocusKeeper />
                <main className="tv-main">
                    <Routes>
                        <Route path="/" element={<Home today={today} />} />
                        <Route path="/games" element={<Games today={today} />} />
                        <Route path="/games/:gameid" element={<Game />} />
                        <Route path="/rankings" element={<Rankings />} />
                        <Route path="/forecast" element={<Forecast />} />
                        <Route path="/march-lab" element={<MarchLab />} />
                        <Route path="/teams" element={<Teams />} />
                        <Route path="/teams/:team" element={<Team />} />
                        <Route path="/settings" element={<Settings />} />
                        <Route path="*" element={<NotFound />} />
                    </Routes>
                </main>
            </TeamColorsProvider>
        </TimepointContext.Provider>
    </BrowserRouter>;
}
