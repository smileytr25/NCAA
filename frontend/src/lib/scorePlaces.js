/** How many digits a pair of scores needs, so both sides match. */
export const scorePlaces = (...scores) => Math.max(2, ...scores.map((score) => String(score ?? "").length));
