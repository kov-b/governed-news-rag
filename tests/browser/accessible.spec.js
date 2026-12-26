// What a machine can find about accessibility: contrast, names, roles, the size of what is pressed.
import { createRequire } from "node:module";
import { readFile } from "node:fs/promises";
import { ask, expect, test } from "./fixtures.js";

/** @import { Page } from "@playwright/test" */

const axe = await readFile(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

/** @param {Page} page */
async function faults(page) {
  await page.evaluate(axe);
  return page.evaluate(async () => {
    const { violations } = await /** @type {any} */ (globalThis).axe.run({ rules: { "target-size": { enabled: true } } });
    return violations.map((/** @type {any} */ v) => `${v.id}: ${v.help}\n${v.nodes.map((/** @type {any} */ n) => `  ${n.target} ${n.failureSummary}`).join("\n")}`);
  });
}

for (const colorScheme of /** @type {const} */ (["light", "dark"])) {
  test.describe(colorScheme, () => {
    test.use({ colorScheme, contextOptions: { reducedMotion: "reduce" } });

    test("the demo, before and after asking", async ({ page }) => {
      await page.goto("/");
      await page.locator("#library").scrollIntoViewIfNeeded();
      await expect(page.locator("#count")).not.toBeEmpty();
      expect(await faults(page)).toEqual([]);
      await page.getByRole("button", { name: "Ask as both companies" }).click();
      await expect(page.locator("#verdict")).toBeVisible();
      for (const name of ["news", "nothing"]) {
        await ask(page, name);
        await expect(page.locator("#own .steps")).toBeVisible();
        await page.locator("#own .steps summary").click();
        expect(await faults(page)).toEqual([]);
      }
    });

    test("the demo on a phone", async ({ page }) => {
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto("/");
      expect(await faults(page)).toEqual([]);
    });

    for (const width of [1366, 320]) {
      test(`a document of one's own, ${width} wide`, async ({ page }) => {
        await page.setViewportSize({ width, height: 850 });
        await page.goto("/");
        await page.getByRole("button", { name: "Add a document of your own" }).click();
        await expect(page.getByRole("dialog")).toBeVisible();
        expect(await faults(page)).toEqual([]);
        await page.getByLabel("Its text").fill("x".repeat(3001));
        expect(await faults(page)).toEqual([]);
        await page.getByRole("button", { name: "Put in an example" }).click();
        await page.getByRole("dialog").getByRole("button", { name: "Beta Bank" }).click();
        expect(await faults(page)).toEqual([]);
        await page.getByRole("dialog").getByRole("button", { name: "Acme Corp" }).click();
        await page.getByRole("button", { name: "Add it" }).click();
        await page.getByRole("button", { name: "As both companies", exact: true }).click();
        await expect(page.locator("#verdict")).toBeVisible();
        expect(await faults(page)).toEqual([]);
        expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
      });
    }

    test("the page about it", async ({ page }) => {
      await page.goto("/about");
      expect(await faults(page)).toEqual([]);
    });
  });
}
