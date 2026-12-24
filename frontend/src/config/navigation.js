// Primary destinations sit in the header; secondary ones live under "More".
export const PRIMARY_NAV = [
    ["Games", "/today"], ["Teams", "/teams"], ["Players", "/players"],
    ["Leaders", "/stats"], ["Rankings", "/rankings"], ["Season Forecast", "/bracketology"],
    ["March Lab", "/march-lab"],
];

export const SECONDARY_NAV = [
    ["Season Timeline", "/timeline"],
    ["Conferences", "/conferences"], ["Matchup lab", "/matchup"],
    ["Scouting", "/scouting"], ["Watchlists", "/watchlists"], ["Analytics booklet", "/booklet"], ["Model evaluation", "/model-evaluation"],
];

export const NAV_LINKS = [["Home", "/"], ...PRIMARY_NAV, ...SECONDARY_NAV, ["Settings", "/settings"]];
