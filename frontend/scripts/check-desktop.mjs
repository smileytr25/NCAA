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
    "/api/teams":teams,
    "/api/players":[{player:"Alex",team:"Team 1",pts:12,trb:4},{player:"Taylor",team:"Team 2",pts:10,trb:8}],
    "/api/games/calendar":{min_date:"2026-03-01",max_date:"2026-03-30"},
    "/api/games/day":{games:[
        {gameid:"one",away_team:"Alpha",home_team:"Beta",away_rank:3,away_points:64,home_points:69,date:"2026-03-16"},
        {gameid:"two",away_team:"Gamma",home_team:"Delta",away_points:62,home_points:72,date:"2026-03-16"},
    ]},
    "/api/bracket/tournament": { projection:{ region_names:regions, games, champion:teams[0] } },
};

for (const team of teams.slice(0,2)) {
    fixtures["/api/teams/"+team.team] = {team,stats:{games:2,points:70+team.seed},roster:[],recent_games:[],upcoming_games:[]};
}
const vite = await createServer({ server:{ host:"127.0.0.1", port:0 }, logLevel:"error" });
let browser;
try {
    await vite.listen();
    browser = await chromium.launch({channel:"chrome"});
    const page = await browser.newPage({reducedMotion:"reduce"});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.setDefaultTimeout(6000);
    await page.route("**/api/**", route => route.fulfill({json:fixtures[decodeURIComponent(new URL(route.request().url()).pathname)] || {}}));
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
    await page.getByLabel("Dock Pivot").click();
    const panel = await page.locator(".companion-panel").boundingBox();
    const body = await page.locator(".court-body").boundingBox();
    assert.ok(body.x + body.width <= panel.x);
    await page.getByLabel("Minimize Pivot").click();
    await page.locator(".pivot-button").click();
    assert.equal(await page.locator("#pivot-question").inputValue(),"Test question");
    await page.getByLabel("Dock Pivot").click();
    await page.getByLabel("Expand Pivot to full screen").click();
    await page.keyboard.press("Escape");
    await page.getByLabel("Minimize Pivot").click();
    const openPage = name => page.getByRole("navigation",{name:"Main navigation"}).getByRole("link",{name,exact:true}).click();
    await page.keyboard.press("Control+k");
    await page.getByRole("combobox",{name:/Find a page/}).fill("Games");
    await page.keyboard.press("Enter");
    await page.locator(".slate .game-card").first().waitFor();
    await page.getByText("Rows",{exact:true}).click();
    await page.getByRole("button",{name:"Top 25",exact:true}).click();
    assert.equal(await page.locator(".slate .game-card").count(),1);
    await page.getByLabel("Filter games by team").fill("Delta");
    await page.getByText("Clear filters").click();
    assert.equal(await page.locator(".slate .game-card").count(),2);
    await openPage("Teams");
    for(const n of [1,2]) await page.getByLabel("Compare Team "+n,{exact:true}).click();
    await page.locator(".team-tray a").click();
    await page.locator(".comparison").waitFor();
    await page.getByLabel("Swap teams").click();
    assert.equal(await page.getByLabel("First team",{exact:true}).inputValue(),"Team 2");
    await openPage("Players");
    await page.getByRole("button",{name:"Rebounds",exact:true}).click();
    await page.locator(".player-directory a").first().waitFor();
    assert.match(await page.locator(".player-directory a").first().innerText(),/Taylor/);
    await openPage("Season Forecast");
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
    await page.getByLabel("Track a team").selectOption("Team 1");
    await page.locator(".team-path button").last().click();
    await page.locator(".champion").waitFor();
    assert.equal(await page.getByLabel("Track a team").inputValue(),"Team 1");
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
