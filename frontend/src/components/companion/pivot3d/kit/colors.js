// Named colors any part can use in place of a hex or a palette role.
export const NAMED = {
    white: "#f7f5ef", black: "#1d1d21", ink: "#1b1206", gold: "#e8b64a", brass: "#d4a537", silver: "#b9c0c8",
    metal: "#9aa3ad", steel: "#7d8791", iron: "#4a4f57", wood: "#8a5a2b", darkwood: "#5a3a1c", leather: "#7a4a26",
    tan: "#c8a878", cream: "#efe4c8", straw: "#e2c16f", denim: "#3f5f8f", red: "#c8102e", green: "#2f7a3e",
    skin: "#d9772f", fur: "#8b5a2b", pink: "#f2a7b0", orange: "#f08a24", yellow: "#f6cd3b", blue: "#2a62b8",
    purple: "#5b2a86", navy: "#1c2a4a", brown: "#6b4226", grey: "#8c9097", charcoal: "#3a3d44", sky: "#8ec5ea",
};

export const named = (color) => NAMED[color] || color;
