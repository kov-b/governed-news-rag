// Every test gets a page that complains: an error in a script, or something the page's strict policy blocked, fails it.
import { test as base } from "@playwright/test";
import { recordings } from "./recordings.js";

export { expect } from "@playwright/test";

export const test = base.extend({
  page: async ({ page }, use) => {
    /** @type {string[]} */
    const complaints = [];
    page.on("pageerror", (error) => complaints.push(String(error)));
    page.on("console", (message) => {
      // a refused request is written there too, and some tests refuse on purpose
      if (message.type() === "error" && !message.text().startsWith("Failed to load resource")) complaints.push(message.text());
    });
    await use(page);
    if (complaints.length) throw new Error(`The page complained: ${complaints.join("\n")}`);
  },
});

/**
 * Type a question of which there is a recording, and send it.
 * @param {import("@playwright/test").Page} page
 * @param {string} name
 */
export async function ask(page, name) {
  const { question, earlier } = recordings[name] ?? {};
  const anew = page.getByRole("button", { name: "Start afresh" });
  if (!earlier && (await anew.isVisible())) await anew.click();
  await page.getByLabel("Your question").fill(question ?? "");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
}
