import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Routes, Route, Link, useLocation } from "react-router-dom";
import { DataState, PageShell, PageHeading } from "./components/ui";
import Home from "./pages/Home";
import Today from "./pages/Today";
import Teams from "./pages/Teams";
import Players from "./pages/Players";
import Stats from "./pages/Stats";
import Rankings from "./pages/Rankings";
import Bracketology from "./pages/Bracketology";
import Watchlists from "./pages/Watchlists";
import TeamDetail from "./pages/TeamDetail";
import TeamTransition from "./pages/TeamTransition";
import TeamAnalytics from "./pages/TeamAnalytics";
import PlayerDetail from "./pages/PlayerDetail";
import GameDetail from "./pages/GameDetail";
import Conferences from "./pages/Conferences";
import Matchup from "./pages/Matchup";
import ModelEvaluation from "./pages/ModelEvaluation";
import Settings from "./pages/Settings";
import { TimepointProvider } from "./context/TimepointContext";

const MarchLab = lazy(() => import("./pages/MarchLab"));

function RoutePosition() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" });
  }, [pathname]);
  return null;
}

function App() {
  return (
      <BrowserRouter>
          <TimepointProvider><RoutePosition /><Routes>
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
              <Route path="/bracketology" element={<Bracketology />} />
              <Route path="/march-lab" element={<Suspense fallback={<PageShell><DataState loading /></PageShell>}><MarchLab /></Suspense>} />
              <Route path="/watchlists" element={<Watchlists />} />
              <Route path="/model-evaluation" element={<ModelEvaluation />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="*" element={<PageShell><PageHeading eyebrow="Page not found" title="Let’s get you back to the court." description="This page may have moved, or the address is incomplete." /><Link to="/today" className="inline-flex rounded-lg bg-accent px-5 py-3 text-sm font-semibold text-on-accent">Explore today’s games →</Link></PageShell>} />
          </Routes></TimepointProvider>
      </BrowserRouter>
  );
}

export default App;
