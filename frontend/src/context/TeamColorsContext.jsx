import { createContext, useContext } from "react";
import { useApi } from "../hooks/useApi";
import { DEFAULTS, candidates, vizVars } from "../lib/matchupColors";

/**
 * Team colors everywhere two teams are drawn: ``--viz-away`` / ``--viz-home`` (the variables every matchup chart
 * reads) are set per game from the teams' own colors. See ``lib/matchupColors`` for how a pair is chosen.
 */
// eslint-disable-next-line react-refresh/only-export-components
export const TeamColorsContext = createContext(null);

/** Loads ``/api/team-colors`` once for the app. The PDF export passes the same map straight to the provider. */
export function TeamColorsProvider({ children, value }) {
    const { data } = useApi(value ? null : "/team-colors");
    return <TeamColorsContext.Provider value={value || data?.teams || {}}>{children}</TeamColorsContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useTeamColors() {
    return useContext(TeamColorsContext) || {};
}

/**
 * Sets the matchup's colors for everything inside: ``a`` takes ``--viz-away`` and ``b`` takes ``--viz-home``, matching
 * how the charts inside use them. ``fallback`` maps a team name to ESPN's game colors for teams the catalog lacks.
 */
export function MatchupColors({ a, b, fallback, className, children }) {
    const themes = useTeamColors();
    const vars = vizVars(a, b, themes, fallback);
    return <div className={className} style={{ display: className ? undefined : "contents", ...vars }}>{children}</div>;
}

/** One team's color as ``--viz-away`` (a chapter's season profile, where only that team is drawn). */
export function TeamColor({ team, className, children }) {
    const themes = useTeamColors();
    const color = candidates(themes[team])[0] || DEFAULTS.away;
    return <div className={className} style={{ display: className ? undefined : "contents", "--viz-away": color }}>{children}</div>;
}
