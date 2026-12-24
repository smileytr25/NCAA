/**
 * Courtside on the phone: its own screens for one hand, over the same API and data as the Mac and TV apps. Loaded
 * instead of the desktop App on phones (lib/device), and added to the home screen it opens full screen like an app.
 * No Watch with Pivot here; "Open on TV" sends a page to the TV app instead.
 */
import { useEffect } from "react";
import { BrowserRouter, NavLink, Route, Routes, useLocation, useNavigationType } from "react-router-dom";
import { CalendarDays, House, ListOrdered, Shield, Trophy } from "lucide-react";
import "./phone.css";
import { TimepointContext } from "../context/timepoint";
import { TeamColorsProvider } from "../context/TeamColorsContext";
import { useEspnSync, useToday, useTodayTimepoint } from "../tv/live";
import Home from "./screens/Home";
import Games from "./screens/Games";
import Game from "./screens/Game";
import Rankings from "./screens/Rankings";
import Forecast from "./screens/Forecast";
import Teams from "./screens/Teams";
import Team from "./screens/Team";
import SeasonTimeline from "../pages/SeasonTimeline";
import { Empty } from "./ui";

const TABS = [
    ["/", House, "Today"],
    ["/games", CalendarDays, "Games"],
    ["/rankings", ListOrdered, "Rankings"],
    ["/forecast", Trophy, "Forecast"],
    ["/teams", Shield, "Teams"],
];

function TabBar() {
    const { pathname } = useLocation();
    const current = (path) => (path === "/" ? pathname === "/" : pathname.startsWith(path));
    return <nav className="ph-tabbar" aria-label="Courtside">
        {TABS.map(([path, Icon, label]) => <NavLink key={path} to={path} end={path === "/"} replace className="ph-tab" aria-current={current(path) ? "page" : undefined}>
            <Icon aria-hidden="true" size={23} strokeWidth={2} />{label}
        </NavLink>)}
    </nav>;
}

/** New screens start at the top; Back keeps where you were (the browser restores it). */
function ScrollTop() {
    const { pathname } = useLocation();
    const navigation = useNavigationType();
    useEffect(() => { if (navigation !== "POP") window.scrollTo(0, 0); }, [pathname, navigation]);
    return null;
}

export default function PhoneApp() {
    const today = useToday();
    useEspnSync();
    const timepoint = useTodayTimepoint(today);
    return <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "")}>
        <TimepointContext.Provider value={timepoint}>
            <TeamColorsProvider>
                <ScrollTop />
                <main className="ph-main">
                    <Routes>
                        <Route path="/timeline" element={<SeasonTimeline phone />} />
                        <Route path="/" element={<Home today={today} />} />
                        <Route path="/games" element={<Games today={today} />} />
                        <Route path="/games/:gameid" element={<Game />} />
                        <Route path="/rankings" element={<Rankings />} />
                        <Route path="/forecast" element={<Forecast />} />
                        <Route path="/teams" element={<Teams />} />
                        <Route path="/teams/:team" element={<Team />} />
                        <Route path="*" element={<Empty title="This page is on the Mac">The phone has the games, rankings, forecast, and teams.</Empty>} />
                    </Routes>
                </main>
                <TabBar />
            </TeamColorsProvider>
        </TimepointContext.Provider>
    </BrowserRouter>;
}
