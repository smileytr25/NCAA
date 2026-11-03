import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";
import { ThemeProvider } from "./context/ThemeProvider";
import { applyTeamTheme, readFavoriteTeam } from "./lib/teamTheme";

applyTeamTheme(readFavoriteTeam());

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <ThemeProvider><App /></ThemeProvider>
  </StrictMode>,
);
