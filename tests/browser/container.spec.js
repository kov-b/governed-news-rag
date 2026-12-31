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
  await expect(page.locator("#verdict")).toBeVisible();
});

test("news comes with its sources, and a follow-up is understood", async ({ page }) => {
  await page.goto("/");
  await ask(page, "news");
  await expect(page.locator("#own .sources a").first()).toHaveAttribute("href", /^https?:\/\//);
  await ask(page, "follow-up");
  // in the free lane Claude reads the earlier question itself, and nobody rewrites the new one
  await expect(page.locator("#own .said")).toContainText("Iceland:");
  await expect(page.locator("#own .sources a").first()).toHaveAttribute("href", /^https?:\/\//);
});

for (const company of ["Acme Corp", "Beta Bank", "No company"]) {
  test(`${company}: the questions that the page offers do have an answer, whatever the person may read`, async ({ page }) => {
    await page.goto("/");
    const form = page.locator("#form");
    await form.getByRole("button", { name: company }).click();
    const questions = await page.evaluate(async (path) => {
      const { answerable, person } = await import(path);
      return /** @type {string[]} */ (answerable[person.company]);
    }, "/static/people.js");
    expect(questions).toHaveLength(3);
    for (const role of company === "No company" ? [null] : ["Public files", "Analyst files too", "Everything"]) {
      if (role) await form.getByRole("button", { name: role }).click();
      for (const question of questions) {
        await page.getByLabel("Your question").fill(question);
        await page.getByRole("button", { name: "Ask", exact: true }).click();
        await expect(page.locator("#told"), `${role}: ${question}`).toHaveText(/ \d sources?\.$/);
      }
    }
  });
}

test("a visitor's own document is found by the company it belongs to, and by nobody else", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Add a document of your own" }).click();
  await page.getByRole("button", { name: "Put in an example" }).click();
  await page.getByRole("button", { name: "Add it" }).click();
  await page.getByRole("button", { name: "As both companies", exact: true }).click();
  const beta = page.getByRole("article", { name: "Beta Bank" });
  await expect(page.getByRole("article", { name: "Acme Corp" })).toContainText("US$48.6 million");
  await expect(page.getByRole("article", { name: "Acme Corp" })).toContainText("Your document: Salary budget 2027");
  await expect(beta).toContainText("Not enough evidence.");
  await expect(beta).not.toContainText("48.6");
  await expect(page.locator("#verdict")).toBeVisible();

  // the same document, given to the other company this time
  await page.getByRole("button", { name: "Change your document" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Beta Bank" }).click();
  await page.getByRole("button", { name: "Add it" }).click();
  await page.getByRole("button", { name: "As both companies", exact: true }).click();
  await expect(beta).toContainText("US$48.6 million");
  await expect(page.getByRole("article", { name: "Acme Corp" })).toContainText("Not enough evidence.");
  await expect(page.getByRole("article", { name: "Acme Corp" })).not.toContainText("48.6");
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
