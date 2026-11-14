import { useCallback, useEffect, useState } from "react";
import CursorTrail from "../components/CursorTrail";
import { ThemeContext } from "./theme";
import { applyTeamTheme, readFavoriteTeam, TEAM_THEMES, THEME_STORAGE_KEY } from "../lib/teamTheme";

export function ThemeProvider({ children }) {
    const [favoriteTeam, setFavoriteTeam] = useState(readFavoriteTeam);
    const [saved, setSaved] = useState(true);
    const selectTeam = useCallback((id) => {
        const team = TEAM_THEMES.find((candidate) => candidate.id === id) || null;
        applyTeamTheme(team);
        setFavoriteTeam(team);
        try {
            if (team) localStorage.setItem(THEME_STORAGE_KEY, team.id);
            else localStorage.removeItem(THEME_STORAGE_KEY);
            setSaved(true);
        } catch { setSaved(false); }
    }, []);
    useEffect(() => {
        const synchronize = (event) => {
            if (event.key !== THEME_STORAGE_KEY && event.key !== null) return;
            const team = readFavoriteTeam();
            setFavoriteTeam(team);
            applyTeamTheme(team);
        };
        window.addEventListener("storage", synchronize);
        return () => window.removeEventListener("storage", synchronize);
    }, []);
    return <ThemeContext.Provider value={{ favoriteTeam, selectTeam, saved }}>
        {favoriteTeam?.logo && <div aria-hidden="true" className="team-wallpaper" style={{ backgroundImage: `url(${favoriteTeam.logo})` }} />}
        <CursorTrail color={favoriteTeam?.primary} />
        {children}
    </ThemeContext.Provider>;
}
