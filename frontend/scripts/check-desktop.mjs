// Run from frontend with Chrome installed. Uses only local fixtures, never the live API.
import assert from "node:assert/strict";
import { chromium } from "playwright-core";
import { createServer } from "vite";

const regions = ["West", "East", "Midwest", "South"];
const teams = Array.from({ length: 16 }, (_, i) => ({
    team: "Team " + (i+1), seed: i+1, win_prob: i%2 ? .4 : .6,
}));
function matchup(region, round, slot) {
    const pair = teams.slice(slot*2, slot*2+2);
    return { region, round, slot, id: [region,round,slot].join("-"), teams: pair, winner: pair[0] };
}
const games = regions.flatMap(region => [1,2,3,4].flatMap(round =>
    Array.from({ length: 16 >> round }, (_, slot) => matchup(region, round, slot))));
games.push(matchup("West",0,0), matchup("",5,0), matchup("",5,1), matchup("",6,0));
const fixtures = {
    "/api/timepoints": { dates:["2026-03-16"], seasons:["2025-26"] },
    "/api/overview": { season:"2025-26", recent_games:[
        { gameid:"first", date:"2026-03-16", away_team:"A", home_team:"B", away_points:70, home_points:65 },
    ] },
    "/api/bracket/tournament": { projection:{ region_names:regions, games, champion:teams[0] } },
};

const vite = await createServer({ server:{ host:"127.0.0.1", port:0 }, logLevel:"error" });
let browser;
try {
    await vite.listen();
    browser = await chromium.launch({channel:"chrome"});
    const page = await browser.newPage({reducedMotion:"reduce"});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.setDefaultTimeout(6000);
    await page.route("**/api/**", route => route.fulfill({json:fixtures[new URL(route.request().url()).pathname] || {}}));
    await page.goto(vite.resolvedUrls.local[0]);
    await page.locator(".court-hero").waitFor();
    for (const width of [1440,1280,1024,800,600]) {
        await page.setViewportSize({width,height:960});
        await page.evaluate(() => document.fonts.ready);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth),width);
    }
    await page.setViewportSize({width:1440,height:960});
    await page.locator(".pivot-button").click();
    await page.locator(".pivot-games button").click();
    await page.locator("#pivot-question").fill("Test question");
    await page.getByLabel("Expand Pivot to full screen").click();
    await page.keyboard.press("Escape");
    await page.getByLabel("Minimize Pivot").click();
    await page.getByRole("navigation",{name:"Main navigation"}).getByText("Season Forecast").click();
    const stage = page.locator(".scene-stage");
    await stage.scrollIntoViewIfNeeded();
    const pose = () => page.locator(".scene-world").getAttribute("style");
    const before = await pose();
    const box = await stage.boundingBox();
    await page.mouse.move(box.x+50,box.y+100);
    await page.mouse.down();
    await page.mouse.move(box.x+180,box.y+175,{steps:6});
    await page.mouse.up();
    assert.notEqual(await pose(),before);
    await page.getByLabel("Reset camera").click();
    await page.locator(".tree-node button").first().click();
    await page.locator(".match-inspector").waitFor();
    await page.getByLabel("Zoom in").click();
    await page.getByLabel("Expand bracket").click();
    for (const region of [...regions,"Final Four"]) {
        await page.getByLabel("Change bracket region").selectOption(region);
        assert.equal(await page.locator(".tree-game").count(),region==="West" ? 16 : region==="Final Four" ? 3 : 15);
    }
    await page.keyboard.press("Escape");
    await page.getByRole("button",{name:"Flat",exact:true}).click();
    await page.getByLabel("Tournament bracket",{exact:true}).waitFor();
    assert.deepEqual(errors,[]);
    console.log("Desktop smoke checks passed");
} finally {
    await browser?.close();
    await vite.close();
}
