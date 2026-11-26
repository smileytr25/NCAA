import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";
import { ThemeProvider } from "./context/ThemeProvider";
import { applyTeamTheme, readFavoriteTeam } from "./lib/teamTheme";

applyTeamTheme(readFavoriteTeam());

// The macOS app draws the page under a transparent title bar; reserve room for it (and for the
// menu bar that slides down over the window in full screen) so neither covers the navigation.
if (window.webkit?.messageHandlers?.courtside) {
  const root = document.documentElement;
  root.classList.add("desktop-app");
  const syncFullScreen = () => root.classList.toggle("desktop-fullscreen", window.outerHeight >= window.screen.height - 1);
  syncFullScreen();
  window.addEventListener("resize", syncFullScreen);
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <ThemeProvider><App /></ThemeProvider>
  </StrictMode>,
);
