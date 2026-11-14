// Screenshot the Pivot Lab with headless Chromium. Needs `npm run dev` running.
//   node scripts/pivot-shots.mjs "<query>" out.png [width]
import { chromium } from "playwright-core";
import { homedir } from "node:os";
const [query = "", out = "pivot-lab.png", width = "1400"] = process.argv.slice(2);
const executablePath = process.env.PIVOT_CHROME || `${homedir()}/Library/Caches/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-mac-arm64/chrome-headless-shell`;
const browser = await chromium.launch({ executablePath, args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
const page = await browser.newPage({ viewport: { width: Number(width), height: 900 }, deviceScaleFactor: 1 });
page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") console.log("console:", m.text()); });
page.on("pageerror", (e) => console.log("pageerror:", e.message));
await page.goto(`http://localhost:5173/pivot-lab.html?${query}`);
await page.waitForSelector("body[data-ready='1']", { timeout: 60000 });
await page.waitForTimeout(query.includes("live") ? 1500 : 200);
await page.screenshot({ path: out, fullPage: true });
await browser.close();
console.log("saved", out);
