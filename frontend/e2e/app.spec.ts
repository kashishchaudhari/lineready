import { readFile } from "node:fs/promises";
import { expect, type Page, test as base } from "@playwright/test";

const test = base.extend<{ page: Page }>({
  page: async ({ page }, use) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => { if (m.type() === "error" && !/status of (422|429|503)|ERR_FAILED/.test(m.text())) errors.push(m.text()); });
    await use(page);
    expect(errors, "no errors in the browser").toEqual([]);
  },
});

/** Find a past shift with a stop, and the slider position where the line is standing still. */
async function shiftWithStop(page: Page, site = "oak") {
  const { past } = await (await page.request.get(`/api/shifts?site=${site}`)).json();
  for (const [n, shift] of past.slice(1).entries()) {
    const { frames } = await (await page.request.get(`/api/replay?site=${site}&shift=${shift}`)).json();
    const at = frames.findIndex((f: { stopped_by: string }) => f.stopped_by);
    if (at > 0) return { back: n + 1, at, part: frames[at].stopped_by as string };
  }
  throw new Error("no stop found");
}
const noSideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth).then((w) => w - page.viewportSize()!.width).then((n) => expect(n, "no sideways scrolling").toBeLessThanOrEqual(0));

test("floor shows every part and opens a story", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".bin")).toHaveCount(16);
  await expect(page.locator(".banner h1")).toHaveText(/All good|help|Watch|stopped/);
  await page.getByRole("button", { name: /^Fans:/ }).click();
  const sheet = page.getByRole("dialog", { name: "Fans" });
  await expect(sheet).toContainText("Chance to run out");
  await noSideways(page);
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
});

test("playing back a stopped line shows what to do", async ({ page }) => {
  const { back, at } = await shiftWithStop(page);
  await page.goto("/");
  for (let i = 0; i < back; i++) {
    await page.getByRole("button", { name: "Earlier shift" }).click();
    await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();
  }
  await page.getByRole("slider", { name: "Time in the shift" }).fill(String(at));
  await expect(page.locator(".banner h1")).toHaveText("Line stopped!");
  await expect(page.locator(".stations li.halt")).toHaveCount(1);
  await page.locator(".todo-card").first().click();
  await page.getByRole("button", { name: "Show me how" }).click();
  await expect(page.locator(".howto li")).toHaveCount(4);
  await page.getByRole("button", { name: "Close" }).click();
  await page.getByRole("button", { name: "Now", exact: true }).click();
  await expect(page.getByRole("slider")).toHaveCount(0);
});

test("the movie plays, pauses and ends", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Earlier shift" }).click();
  const time = page.getByRole("slider", { name: "Time in the shift" });
  await expect(async () => expect(Number(await time.inputValue())).toBeGreaterThan(2)).toPass();
  await page.getByRole("button", { name: "Pause" }).click();
  const v = await time.inputValue();
  await page.waitForTimeout(900);
  expect(await time.inputValue()).toBe(v);
  await time.fill("95");
  await page.getByRole("button", { name: "Play this shift" }).click();
  await expect(page.getByRole("button", { name: "Play this shift" })).toBeVisible();
  expect(await time.inputValue()).toBe("96");
});

test("3D floor draws and a tower can be tapped", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "3D" }).click();
  const canvas = page.locator(".solid canvas");
  await expect(canvas).toBeVisible();
  await page.waitForTimeout(800);
  const b = (await canvas.boundingBox())!;
  // the jars stand in a row across the middle, so tap along that row like a person would
  search: for (const y of [0.52, 0.48, 0.56, 0.44])
    for (let x = 0.4; x < 0.6; x += 0.02) {
      await page.mouse.click(b.x + b.width * x, b.y + b.height * y);
      if (await page.getByRole("dialog").isVisible()) break search;
    }
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Flat" }).click();
  await expect(page.locator(".bin")).toHaveCount(16);
});

test("switching factory is remembered", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "River" }).click();
  await expect(page.locator(".bin")).toHaveCount(9);
  await page.reload();
  await expect(page.locator(".bin")).toHaveCount(9);
  await noSideways(page);
});

test("numbers page adds up, and the file matches it", async ({ page }) => {
  await page.goto("/#numbers");
  await expect(page.locator(".columns button")).toHaveCount(12);
  await expect(page.locator(".tiles li")).toHaveCount(3);
  await noSideways(page);
  const api = await (await page.request.get("/api/numbers?site=oak")).json();
  const quiet = api.shifts.findIndex((s: { stops: number }) => s.stops === 0), i = quiet >= 0 ? quiet : 0;
  await page.locator(".columns button").nth(i).click();
  await expect(page.locator(".picked")).toContainText(`${api.shifts[i].units} built`);
  await expect(page.locator(".picked")).toContainText(`$${api.shifts[i].money_lost.toLocaleString("en-US")} lost`);
  const wait = page.waitForEvent("download");
  await page.getByRole("link", { name: "Get the file" }).click();
  const lines = (await readFile(await (await wait).path(), "utf8")).trim().split("\n");
  expect(lines[0]).toContain("site,plant,product,shift");
  expect(lines.length).toBeGreaterThanOrEqual(25);
});

test("trying more carts gives a clear answer", async ({ page }) => {
  await page.goto("/#try");
  await expect(page.getByRole("heading", { name: "This is today" })).toBeVisible();
  await page.getByRole("slider", { name: /Carts/ }).fill("4");
  await expect(page.locator(".verdict h2")).toHaveText(/Saves|Costs|About the same/);
  await page.getByRole("slider", { name: /Line speed/ }).fill("130");
  await page.getByRole("slider", { name: /Carts/ }).fill("1");
  await expect(page.locator(".verdict h2")).toHaveText(/Costs/);
  await page.locator(".recipes button").first().click({ timeout: 25_000 });
  await expect(page.locator(".verdict h2")).toHaveText(/Saves/);
  await noSideways(page);
  await page.getByRole("button", { name: "Start over" }).click();
  await expect(page.getByRole("heading", { name: "This is today" })).toBeVisible();
});

test("a broken list is fixed, and the fixed list passes", async ({ page }) => {
  await page.goto("/#check");
  await page.getByRole("button", { name: "Try a practice list" }).click();
  await expect(page.locator(".banner h1")).toHaveText(/Found \d+ mistakes/);
  expect(await page.locator(".problems li").count()).toBeGreaterThanOrEqual(5);
  await noSideways(page);
  const wait = page.waitForEvent("download");
  await page.getByRole("button", { name: "Get the fixed list" }).click();
  const text = await readFile(await (await wait).path(), "utf8");
  expect(text).toContain("part,station,per_unit");
  await page.getByRole("button", { name: "Check another" }).click();
  await page.getByLabel("Parts list file").setInputFiles({ name: "fixed.csv", mimeType: "text/csv", buffer: Buffer.from(text) });
  await expect(page.locator(".banner h1")).toHaveText("Your list is great!");
});

test("a wrong file gets a kind answer", async ({ page }) => {
  await page.goto("/#check");
  await page.getByLabel("Parts list file").setInputFiles({ name: "cat.csv", mimeType: "text/csv", buffer: Buffer.from("meow") });
  await expect(page.getByRole("alert")).toContainText("Missing columns");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("Drop your list here")).toBeVisible();
});

test("score page is honest about both ways", async ({ page }) => {
  await page.goto("/#score");
  await expect(page.locator(".versus .dots10")).toHaveCount(2);
  const before = await page.locator(".versus b").allTextContents();
  await page.getByRole("button", { name: "20", exact: true }).click();
  await expect.poll(() => page.locator(".versus b").allTextContents()).not.toEqual(before);
  await expect(page.getByRole("heading", { name: "News is fresh" })).toBeVisible();
  await noSideways(page);
});

const openChat = async (page: Page) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Ask Bo the robot" }).click();
  return { chat: page.getByRole("dialog", { name: "Chat with Bo" }), said: page.locator(".says .bubble"), box: page.getByLabel("Your question") };
};

test("Bo answers easy and typed questions", async ({ page }) => {
  const { said, box } = await openChat(page);
  await page.getByRole("button", { name: "A cart is broken!" }).click();
  await expect(said.last()).toContainText(/helper|safe/i);
  await page.getByRole("button", { name: "Show me how" }).click();
  await expect(page.locator(".howto h3")).toHaveText("A cart is broken");
  await expect(page.locator(".howto li").last()).toBeInViewport();
  await box.fill("<img src=x onerror=alert(1)> how many did we build?");
  await box.press("Enter");
  await expect(said.last()).toContainText("We built");
  await expect(page.locator(".bubble img")).toHaveCount(0);
  await expect(page.locator(".bubble.me")).toHaveCount(2);
  await expect(said.last()).toBeInViewport();
  await noSideways(page);
});

test("Bo keeps the chat, remembers the topic, and can start again", async ({ page }) => {
  const { chat, said, box } = await openChat(page);
  await page.getByRole("button", { name: "What runs out first?" }).click();
  await expect(said).toHaveCount(2);
  const sent = page.waitForRequest((r) => r.url().endsWith("/api/ask"));
  await box.fill("why?");
  await page.getByRole("button", { name: "Send" }).click();
  expect((await sent).postDataJSON()).toMatchObject({ text: "why?", earlier: ["What runs out first?"] });
  await expect(said).toHaveCount(3);
  await page.keyboard.press("Escape");
  await expect(chat).toBeHidden();
  await page.getByRole("button", { name: "Ask Bo the robot" }).click();
  await expect(said).toHaveCount(3);
  await page.getByRole("button", { name: "Start again" }).click();
  await expect(said).toHaveCount(1);
  await page.getByRole("button", { name: "Close" }).click();
  await expect(chat).toBeHidden();
});

test("a lost answer can be tried again", async ({ page }) => {
  const { said } = await openChat(page);
  await page.route("**/api/ask", (r) => r.abort());
  await page.getByRole("button", { name: "How many did we build?" }).click();
  await expect(page.locator(".bubble.bad")).toBeVisible();
  await page.unroute("**/api/ask");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(said.last()).toContainText("We built");
  await expect(page.locator(".bubble.me")).toHaveCount(1);
});

test("an answer from Claude says so", async ({ page }) => {
  const { said } = await openChat(page);
  await page.route("**/api/ask", (r) => r.fulfill({ json: { answer: "Fans run out in 12 minutes.", docs: [], by: "ai", part: "fans" } }));
  await page.getByRole("button", { name: "What runs out first?" }).click();
  await expect(said.last()).toContainText("Claude, using live data");
});

test("when the server is gone, the page says so and recovers", async ({ page }) => {
  await page.route("**/api/**", (r) => r.abort());
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("can't reach the factory");
  await page.unroute("**/api/**");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator(".bin").first()).toBeVisible();
});

test("old news never looks live", async ({ page }) => {
  await page.clock.install();
  await page.goto("/");
  await expect(page.locator(".bin").first()).toBeVisible();
  await page.route("**/api/floor*", (r) => r.fulfill({ status: 503, json: { detail: "asleep" } }));
  await page.clock.runFor(21_000);
  await expect(page.locator(".banner h1")).toHaveText("Waiting for news…");
  await expect(page.locator(".scene.old")).toBeVisible();
  await page.unroute("**/api/floor*");
  await page.clock.runFor(4_000);
  await expect(page.locator(".scene.old")).toHaveCount(0);
});

test("works with only a keyboard", async ({ page, isMobile }) => {
  test.skip(isMobile, "desktop only");
  await page.goto("/");
  await page.locator(".bin").first().focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".bin").first()).toBeFocused();
});
