import { createContext } from "react";

export const ThemeContext = createContext({ favoriteTeam: null, selectTeam: () => {}, saved: true });
