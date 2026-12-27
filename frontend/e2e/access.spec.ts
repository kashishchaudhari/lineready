import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const scan = async (page: Page) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.slice(0, 3).map((n) => `${n.target} ${n.any[0]?.message ?? ""}`).join(" | ")}`)).toEqual([]);
};
test("everyone can use the floor and its pop-ups", async ({ page }) => {
  await page.goto("/"); await page.locator(".bin").first().waitFor(); await scan(page);
  await page.locator(".bin").first().click(); await page.getByRole("dialog").waitFor(); await scan(page);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Ask Bo the robot" }).click(); await page.getByRole("button", { name: "A cart is broken!" }).click();
  await page.getByRole("button", { name: "Show me how" }).waitFor(); await scan(page);
});
test("everyone can use the other pages", async ({ page }) => {
  await page.goto("/#try"); await page.locator(".recipes button").first().click({ timeout: 25_000 }); await page.locator(".verdict.better").waitFor(); await scan(page);
  await page.goto("/#numbers"); await page.locator(".columns").waitFor(); await scan(page);
  await page.goto("/#check"); await page.getByText("Drop your list here").waitFor(); await scan(page);
  await page.getByRole("button", { name: "Try a practice list" }).click(); await page.locator(".problems").waitFor(); await scan(page);
  await page.goto("/#score"); await page.locator(".versus").waitFor(); await scan(page);
});
