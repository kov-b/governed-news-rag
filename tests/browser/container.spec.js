// The real thing in a real browser: the container that goes online, with its database, its search and its rules. Only
// Claude is a stand-in (stand_in.py), so it needs no key and costs nothing:
//
//     docker run --detach --name demo --publish 8080:8080 --volume "$PWD/tests/browser:/stand-in:ro" \
//         --env ANTHROPIC_API_KEY=none --env ANTHROPIC_BASE_URL=http://127.0.0.1:18097 demo
//     docker exec --detach demo python /stand-in/stand_in.py
//     SITE=http://localhost:8080 npm test
import { ask, expect, test } from "./fixtures.js";

test("Acme finds its secret on the page, and Beta doesn't", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Ask as both companies" }).click();
  const beta = page.getByRole("article", { name: "Beta Bank" });
  await expect(page.getByRole("article", { name: "Acme Corp" })).toContainText("970 tonnes");
  await expect(beta).toContainText("None of the documents I was given mentions ACM-2066.");
  await expect(beta).not.toContainText("970");
  await expect(page.getByText("It never had it.")).toBeVisible();
});

test("news comes with its sources, and a follow-up is understood", async ({ page }) => {
  await page.goto("/");
  await ask(page, "news");
  await expect(page.locator("#own .sources a").first()).toHaveAttribute("href", /^https?:\/\//);
  await ask(page, "follow-up");
  await expect(page.locator("#own")).toContainText("Understood as: What happened in Iceland this week?");
});

test("somebody in crisis gets numbers to call", async ({ page }) => {
  await page.goto("/");
  await ask(page, "crisis");
  await expect(page.locator("#own .said")).toContainText("call or text 988");
});

test("the picture is drawn from what the database counted", async ({ page }) => {
  await page.goto("/");
  await page.locator("#library").scrollIntoViewIfNeeded();
  await expect(page.locator("#count")).toHaveText(/^Someone cleared at Acme Corp can read [\d,]+ of [\d,]+ documents\. The other \d+ don't exist for them\.$/);
});
