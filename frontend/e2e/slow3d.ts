// How does the 3D floor behave with no graphics card and a slow processor? node --experimental-strip-types e2e/slow3d.ts
import { chromium } from "@playwright/test";

const url = process.env.URL ?? "http://localhost:8000";
const b = await chromium.launch({ channel: process.env.CI ? undefined : "chrome", args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
const cdp = await p.context().newCDPSession(p);
await p.goto(url); await p.locator(".bin").first().waitFor();
await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
await p.getByRole("button", { name: "3D" }).click(); await p.locator(".solid canvas").waitFor();
await p.waitForTimeout(4000);
const r = await p.evaluate(() => new Promise<{ fps: number; worst: number }>((done) => {
  const t0 = performance.now(); let n = 0, last = t0, worst = 0;
  const tick = (t: number) => { n++; worst = Math.max(worst, t - last); last = t; if (t - t0 < 4000) requestAnimationFrame(tick); else done({ fps: Math.round((n * 1000) / (t - t0)), worst: Math.round(worst) }); };
  requestAnimationFrame(tick);
}));
const box = (await p.locator(".solid canvas").boundingBox())!; const t = Date.now();
for (let i = 0; i < 10; i++) await p.mouse.click(box.x + 20 + i, box.y + 20);
console.log(`page frames per second ${r.fps}, longest freeze ${r.worst} ms, one click takes ${(Date.now() - t) / 10} ms`);
await b.close();
