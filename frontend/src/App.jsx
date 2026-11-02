import { BrowserRouter, Routes, Route } from "react-router-dom";
import Home from "./pages/Home";
import Today from "./pages/Today";
import Teams from "./pages/Teams";
import Players from "./pages/Players";
import Stats from "./pages/Stats";
import Rankings from "./pages/Rankings";
import Bracketology from "./pages/Bracketology";
import Schedule from "./pages/Schedule";
import Watchlists from "./pages/Watchlists";
import TeamDetail from "./pages/TeamDetail";
import TeamTransition from "./pages/TeamTransition";
import TeamAnalytics from "./pages/TeamAnalytics";
import PlayerDetail from "./pages/PlayerDetail";
import GameDetail from "./pages/GameDetail";
import Conferences from "./pages/Conferences";
import Matchup from "./pages/Matchup";
import { TimepointProvider } from "./context/TimepointContext";

function App() {
  return (
      <BrowserRouter>
          <TimepointProvider><Routes>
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
              <Route path="/schedule" element={<Schedule />} />
              <Route path="/watchlists" element={<Watchlists />} />
          </Routes></TimepointProvider>
      </BrowserRouter>
  );
}

export default App;
