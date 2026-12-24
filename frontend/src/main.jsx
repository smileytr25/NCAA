import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";
import { ThemeProvider } from "./context/ThemeProvider";
import { applyTeamTheme, readFavoriteTeam } from "./lib/teamTheme";
import { installTvRemote, isPhone, isTvApp } from "./lib/tvRemote";

applyTeamTheme(readFavoriteTeam());

// The macOS app draws the page under a transparent title bar; reserve room for it (and for the
// menu bar that slides down over the window in full screen) so neither covers the navigation.
if (window.webkit?.messageHandlers?.courtside) {
  const root = document.documentElement;
  root.classList.add("desktop-app");
  const syncFullScreen = () => root.classList.toggle("desktop-fullscreen", window.outerHeight >= window.screen.height - 1);
  syncFullScreen();
  window.addEventListener("resize", syncFullScreen);
  // The header (and Pivot's title bar) moves the window, like a title bar: press on any empty part of it and drag.
  // Links, buttons, fields and open menus keep their clicks. The app does the drag (CourtsideWebView in Courtside.swift).
  const DRAG_AREAS = ".app-header, .pivot-titlebar";
  const INTERACTIVE = "a, button, input, select, textarea, label, summary, [role='button'], [role='combobox'], [role='menu'], [role='menuitem'], [role='listbox'], [role='option'], [role='tab'], [contenteditable], .popover";
  const dragTarget = (event) => event.button === 0 && event.target instanceof Element
    && event.target.closest(DRAG_AREAS) && !event.target.closest(INTERACTIVE);
  document.addEventListener("mousedown", (event) => {
    if (!dragTarget(event)) return;
    event.preventDefault();
    window.webkit.messageHandlers.courtside.postMessage({ action: event.detail === 2 ? "titlebar-double-click" : "drag" });
  });
}

// The Google TV app (tv/) gets its own interface, built for a remote (src/tv), loaded only there.
if (isTvApp()) {
  installTvRemote();
  import("./tv/TvApp").then(({ default: TvApp }) => createRoot(document.getElementById("root")).render(
    <StrictMode><TvApp /></StrictMode>,
  ));
} else if ((isPhone() || import.meta.env.VITE_STATIC === "1") && !window.location.pathname.includes("/pivot/")) {
  // (Pivot's panel, /pivot/..., is the desktop app's on every device: the Mac's window and the TV's overlay.)
  // Phones get their own interface too (src/phone), also loaded only there. The static site (no server) has no
  // desktop app to offer, so computers get the phone app there too, centered.
  document.documentElement.classList.add("phone-app");
  import("./phone/PhoneApp").then(({ default: PhoneApp }) => createRoot(document.getElementById("root")).render(
    <StrictMode><PhoneApp /></StrictMode>,
  ));
} else {
  const tvOverlay = window.location.pathname.startsWith("/pivot/") && new URLSearchParams(window.location.search).get("tv") === "1";
  if (!tvOverlay && !isPhone()) {
    document.documentElement.classList.add("court-desktop");
    import("./desktop.css");
  }
  // The Mac app shares March Lab's saved games with the TV app (through Courtside's server).
  import("./lib/notebookSync").then(({ installNotebookSync }) => installNotebookSync());
  // A game started on the TV puts up the Mac's Pivot menu too.
  import("./lib/tvWatching").then(({ installTvWatching }) => installTvWatching());
  createRoot(document.getElementById("root")).render(
    <StrictMode>
      <ThemeProvider><App /></ThemeProvider>
    </StrictMode>,
  );
}
