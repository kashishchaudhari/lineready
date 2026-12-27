// Take pictures of every page for a human to look at: node --experimental-strip-types e2e/shots.ts <folder>
import { chromium } from "@playwright/test";

const out = process.argv[2]!, url = process.env.URL ?? "http://localhost:8000";
const b = await chromium.launch({ channel: "chrome" });
await Promise.all(([["desk", 1280, 900], ["tab", 820, 1100], ["phone", 375, 760]] as const).map(async ([name, width, height]) => {
  const p = await b.newPage({ viewport: { width, height } });
  const { past } = await (await p.request.get(`${url}/api/shifts?site=oak`)).json();
  let back = 0, at = 0;
  for (const [n, s] of past.slice(1).entries()) {
    const { frames } = await (await p.request.get(`${url}/api/replay?site=oak&shift=${s}`)).json();
    at = frames.findIndex((f: { stopped_by: string }) => f.stopped_by);
    if (at > 0) { back = n + 1; break; }
  }
  await p.goto(url); await p.locator(".bin").first().waitFor();
  await p.screenshot({ path: `${out}/${name}-floor.png`, fullPage: true });
  for (let i = 0; i < back; i++) { await p.getByRole("button", { name: "Earlier shift" }).click(); await p.getByRole("button", { name: "Pause" }).waitFor(); }
  await p.getByRole("slider").fill(String(at)); await p.waitForTimeout(1300);
  await p.screenshot({ path: `${out}/${name}-stop.png`, fullPage: true });
  await p.locator(".todo-card").first().click(); await p.waitForTimeout(400);
  await p.screenshot({ path: `${out}/${name}-part.png` });
  await p.keyboard.press("Escape");
  await p.getByRole("button", { name: "3D" }).click(); await p.locator("canvas").waitFor(); await p.waitForTimeout(2500);
  await p.screenshot({ path: `${out}/${name}-3d.png` });
  await p.goto(`${url}/#try`); await p.locator(".recipes button").first().click({ timeout: 30_000 }); await p.locator(".verdict.better").waitFor(); await p.waitForTimeout(700);
  await p.screenshot({ path: `${out}/${name}-try.png`, fullPage: true });
  await p.goto(`${url}/#numbers`); await p.locator(".columns").waitFor(); await p.waitForTimeout(500); await p.screenshot({ path: `${out}/${name}-numbers.png`, fullPage: true });
  await p.goto(`${url}/#check`); await p.waitForTimeout(400); await p.screenshot({ path: `${out}/${name}-check.png`, fullPage: true });
  await p.getByRole("button", { name: "Try a practice list" }).click(); await p.locator(".problems").waitFor(); await p.waitForTimeout(500);
  await p.screenshot({ path: `${out}/${name}-report.png`, fullPage: true });
  await p.goto(`${url}/#score`); await p.locator(".versus").waitFor(); await p.waitForTimeout(600); await p.screenshot({ path: `${out}/${name}-score.png`, fullPage: true });
  await p.getByRole("button", { name: "Ask Bo the robot" }).click(); await p.getByRole("button", { name: "What runs out first?" }).click(); await p.waitForTimeout(900);
  await p.screenshot({ path: `${out}/${name}-ask.png` });
  await p.close();
}));
await b.close();
