import { RoutePosition } from "./components/DetailNavigation";
import { lazy, Suspense } from "react";
import { BrowserRouter, Routes, Route, Link, useLocation } from "react-router-dom";
import { DataState, PageShell, SkeletonCards } from "./components/ui";
import Home from "./pages/Home";
import Today from "./pages/Today";
import Teams from "./pages/Teams";
import Players from "./pages/Players";
import Stats from "./pages/Stats";
import Rankings from "./pages/Rankings";
import SeasonTimeline from "./pages/SeasonTimeline";
import Watchlists from "./pages/Watchlists";
import TeamDetail from "./pages/TeamDetail";
import PlayerDetail from "./pages/PlayerDetail";
import Conferences from "./pages/Conferences";
import Matchup from "./pages/Matchup";
import PivotLive from "./pages/PivotLive";
import { TimepointProvider } from "./context/TimepointContext";
import { CompanionProvider } from "./context/CompanionContext";
import { TeamColorsProvider } from "./context/TeamColorsContext";
import Companion from "./components/companion/Companion";
import { UpdateBanner } from "./components/AppUpdates";

const Bracketology = lazy(() => import("./pages/Bracketology"));
const TeamTransition = lazy(() => import("./pages/TeamTransition"));
const Scouting = lazy(() => import("./pages/Scouting"));
const ModelEvaluation = lazy(() => import("./pages/ModelEvaluation"));
const TeamAnalytics = lazy(() => import("./pages/TeamAnalytics"));
const GameDetail = lazy(() => import("./pages/GameDetail"));
const Settings = lazy(() => import("./pages/Settings"));
const MarchLab = lazy(() => import("./pages/MarchLab"));
const Booklet = lazy(() => import("./pages/Booklet"));

function RouteContent({ children }) {
  return <Suspense fallback={<PageShell><DataState loading loadingMessage="Opening Courtside page…" skeleton={<SkeletonCards count={6} />} /></PageShell>}>
    {children}
  </Suspense>;
}

/** The site-wide extras, left off the Watch with Pivot panel. */
function AppChrome() {
  const { pathname } = useLocation();
  if (pathname.startsWith("/pivot/")) return null;
  return <><Companion /><UpdateBanner /></>;
}

function App() {
  return (
      <BrowserRouter>
          <TimepointProvider><TeamColorsProvider><CompanionProvider><RoutePosition /><RouteContent><Routes>
              <Route path="/" element={<Home />} />
              <Route path="/today" element={<Today />} />
              <Route path="/teams" element={<Teams />} />
              <Route path="/teams/:team" element={<TeamDetail />} />
              <Route path="/teams/:team/transition" element={<TeamTransition />} />
              <Route path="/teams/:team/analytics" element={<TeamAnalytics />} />
              <Route path="/players" element={<Players />} />
              <Route path="/players/:player" element={<PlayerDetail />} />
              <Route path="/games/:gameid" element={<GameDetail />} />
              <Route path="/conferences" element={<Conferences />} />
              <Route path="/matchup" element={<Matchup />} />
              <Route path="/stats" element={<Stats />} />
              <Route path="/rankings" element={<Rankings />} />
              <Route path="/timeline" element={<SeasonTimeline />} />
              <Route path="/bracketology" element={<Bracketology />} />
              <Route path="/march-lab" element={<MarchLab />} />
              <Route path="/scouting" element={<Scouting />} />
              <Route path="/watchlists" element={<Watchlists />} />
              <Route path="/booklet" element={<Booklet />} />
              <Route path="/model-evaluation" element={<ModelEvaluation />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="/pivot/:gameid" element={<PivotLive />} />
              <Route path="*" element={<PageShell><div className="flex flex-col items-center py-24 text-center"><p className="text-[13px] font-semibold tabular-nums text-accent">404</p><h1 className="mt-3 text-4xl font-semibold tracking-[-0.03em] text-slate-100 sm:text-5xl">This page is out of bounds.</h1><p className="mt-4 max-w-md text-[15px] leading-7 text-slate-400">It may have moved, or the address is incomplete.</p><div className="mt-8 flex flex-wrap justify-center gap-3"><Link to="/today" className="btn btn-primary btn-lg">Today’s games</Link><Link to="/" className="btn btn-secondary btn-lg">Home</Link></div></div></PageShell>} />
          </Routes></RouteContent><AppChrome /></CompanionProvider></TeamColorsProvider></TimepointProvider>
      </BrowserRouter>
  );
}

export default App;
