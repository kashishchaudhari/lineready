import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const channel = process.env.CI ? undefined : "chrome";
export default defineConfig({
  testDir: "e2e",
  outputDir: join(tmpdir(), "lineready-e2e"),
  timeout: 40_000,
  expect: { timeout: 12_000 },
  workers: 4,
  fullyParallel: true,
  reporter: "line",
  // NO_GPU=1 draws 3D without a graphics card, like GitHub's machines and very old laptops
  use: { baseURL: process.env.URL ?? "http://localhost:8000", channel, launchOptions: { args: process.env.NO_GPU ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : [] } },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } } },
    { name: "phone", use: { viewport: { width: 375, height: 760 }, hasTouch: true, isMobile: true } },
  ],
});
