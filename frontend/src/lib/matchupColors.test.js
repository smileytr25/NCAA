import test from "node:test";
import assert from "node:assert/strict";
import { DEFAULTS, candidates, contrast, distinct, fitColor, matchupColors, vizVars } from "./matchupColors.js";

const themes = {
    Duke: { primary: "#00539b", secondary: "#ffffff" },
    UConn: { primary: "#0c2340", secondary: "#a2aaad" },
    Pitt: { primary: "#003594", secondary: "#ffb81c" },
    "Penn State": { primary: "#061440", secondary: "#ffffff" },
    TCU: { primary: "#4d1979", secondary: "#ffffff" },
    Army: { primary: "#000000", secondary: "#d6c499" },
    Texas: { primary: "#bf5700", secondary: "#ffffff" },
    "Michigan State": { primary: "#173f35", secondary: "#ffffff" },
};

test("every fitted color reads on the dark screen and on white paper", () => {
    for (const hex of ["#00539b", "#0c2340", "#ffb81c", "#4d1979", "#ffffff", "#e4002b", "#061440"]) {
        const fitted = fitColor(hex);
        assert.ok(contrast(fitted, "#151517") >= 3 && contrast(fitted, "#ffffff") >= 3, `${hex} -> ${fitted}`);
    }
});

test("grays, black and white aren't a team's identity", () => {
    assert.equal(candidates(themes.Duke).length, 1); // white secondary dropped
    assert.equal(candidates(themes.UConn).length, 1); // gray secondary dropped
    assert.equal(candidates(themes.Army).length, 1); // black primary dropped, gold kept
});

test("distinct colors keep both primaries", () => {
    const colors = matchupColors("Duke", "Texas", themes);
    assert.equal(colors.Duke, fitColor("#00539b"));
    assert.equal(colors.Texas, fitColor("#bf5700"));
});

test("blue against purple is too close for protanopia, so one goes lighter or darker instead of taking a default", () => {
    const colors = matchupColors("Duke", "TCU", themes);
    assert.ok(distinct(colors.Duke, colors.TCU));
    assert.ok(![colors.Duke, colors.TCU].some((c) => c === DEFAULTS.home || c === DEFAULTS.away));
});

test("when the primaries clash, a secondary steps in", () => {
    const colors = matchupColors("Pitt", "Penn State", themes);
    assert.equal(colors["Penn State"], fitColor("#061440"));
    assert.equal(colors.Pitt, fitColor("#ffb81c")); // Pitt's gold, not a second navy
    assert.ok(distinct(colors.Pitt, colors["Penn State"]));
});

test("with no usable secondary, a lighter or darker shade of a team's own color steps in before a default", () => {
    const colors = matchupColors("Duke", "UConn", themes);
    assert.ok(distinct(colors.Duke, colors.UConn));
    assert.ok(![colors.Duke, colors.UConn].some((c) => c === DEFAULTS.home || c === DEFAULTS.away));
});

test("Duke against Michigan State stays blue and green, never the default orange", () => {
    const colors = matchupColors("Michigan State", "Duke", themes);
    assert.equal(colors["Michigan State"], fitColor("#173f35"));
    assert.notEqual(colors.Duke, DEFAULTS.home);
    assert.notEqual(colors.Duke, DEFAULTS.away);
    assert.ok(distinct(colors.Duke, colors["Michigan State"]));
});

test("when a default must step in, it's whichever slot color doesn't clash", () => {
    const colors = matchupColors("Nowhere", "Duke", { Duke: themes.Duke });
    assert.equal(colors.Duke, fitColor("#00539b"));
    assert.ok(distinct(colors.Duke, colors.Nowhere));
});

test("colors follow the team whichever side it's listed on", () => {
    assert.deepEqual(matchupColors("Pitt", "Penn State", themes), matchupColors("Penn State", "Pitt", themes));
    const vars = vizVars("Penn State", "Pitt", themes);
    assert.equal(vars["--viz-away"], fitColor("#061440"));
    assert.equal(vars["--viz-home"], fitColor("#ffb81c"));
});

test("teams missing from the catalog use ESPN's game colors, then the defaults", () => {
    const colors = matchupColors("Le Moyne", "Duke", themes, { "Le Moyne": { primary: "006a4e" } });
    assert.equal(colors["Le Moyne"], fitColor("#006a4e"));
    const none = matchupColors("Nowhere A", "Nowhere B", {});
    assert.deepEqual(Object.values(none).sort(), [DEFAULTS.away, DEFAULTS.home].sort());
});
