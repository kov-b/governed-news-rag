// A document of the visitor's own: adding it, asking about it as both companies, and taking it away again.
import { devices } from "@playwright/test";
import { about, example } from "../../web/static/example.js";
import { expect, test } from "./fixtures.js";
import { mine } from "./recordings.js";

/** @import { Page } from "@playwright/test" */

/** @param {Page} page */
const form = (page) => page.getByRole("dialog", { name: "A document of your own" });
/** @param {Page} page */
const opener = (page) => page.getByRole("button", { name: "Add a document of your own" });
/** @param {Page} page */
const note = (page) => page.getByRole("group", { name: "Your document" });
/** @param {Page} page */
const box = (page) => page.getByLabel("Your question");

/** @param {Page} page */
async function addTheExample(page) {
  await opener(page).click();
  await form(page).getByRole("button", { name: "Put in an example" }).click();
  await form(page).getByRole("button", { name: "Add it" }).click();
}

/** What the page sends with its questions. Nobody answers. @param {Page} page */
async function listen(page) {
  /** @type {any[]} */
  const sent = [];
  await page.route("**/stream", (route) => {
    sent.push(route.request().postDataJSON());
    return route.fulfill({ status: 500, json: {} });
  });
  return sent;
}

test("asked as both companies, the one it belongs to gets the answer and the other doesn't", async ({ page }) => {
  /** @type {any[]} */
  const sent = [];
  page.on("request", (request) => request.url().endsWith("/stream") && sent.push([request.headers().authorization, request.postDataJSON()]));
  await page.goto("/");
  await addTheExample(page);
  await expect(note(page)).toContainText("With your document: Salary budget 2027");
  await expect(note(page)).toContainText("It belongs to Acme Corp. Only cleared people may read it.");
  await expect(box(page)).toHaveValue(about);
  await expect(box(page)).toBeFocused();
  await page.getByRole("button", { name: "As both companies", exact: true }).click();

  const acme = page.getByRole("article", { name: "Acme Corp" });
  const beta = page.getByRole("article", { name: "Beta Bank" });
  await expect(acme).toContainText("US$48.6 million");
  await expect(acme.locator(".sources li")).toHaveText(/Your document: Salary budget 2027\s*added by you, restricted$/);
  await expect(beta).toContainText("Not enough evidence.");
  await expect(beta).not.toContainText("48.6");
  await expect(beta).not.toContainText("Salary budget");
  await expect(page.locator("#verdict")).toBeVisible();
  await expect(page.locator("#stage")).toContainText("With your document, “Salary budget 2027”. It belongs to Acme Corp.");
  await expect(page.locator("#told")).toHaveText(/^Acme Corp: .*US\$48\.6 million.* 1 source\. Beta Bank: Not enough evidence\..* It never had it\.$/);
  // two questions, each with the same document. Who asks says the badge, not the document
  expect(sent).toEqual(["acme_corp", "beta_bank"].map((who) => [`Bearer ${who}:restricted`, { question: about, own_document: mine }]));
});

test("a colleague without clearance doesn't get it either", async ({ page }) => {
  await page.goto("/");
  await addTheExample(page);
  const answer = page.getByRole("article", { name: "The answer" });
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(answer).toContainText("US$48.6 million");
  await page.locator("#form").getByRole("button", { name: "Analyst files too" }).click();
  await box(page).fill(about);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(answer).toContainText("Not enough evidence.");
  await expect(answer).not.toContainText("48.6");
});

test("with the keyboard alone: write it, say whose it is, ask, and take it away", async ({ page }) => {
  const sent = await listen(page);
  await page.goto("/");
  await opener(page).focus();
  await page.keyboard.press("Enter");
  await expect(form(page)).toBeVisible();
  // nothing behind the form can be reached while it is open
  const focused = () => page.evaluate(() => document.activeElement?.closest("dialog") !== null || document.activeElement === document.body);
  for (let i = 0; i < 14; i++) {
    await page.keyboard.press("Tab");
    expect(await focused()).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(form(page)).toBeHidden();
  await expect(opener(page)).toBeFocused();

  await page.keyboard.press("Enter");
  await form(page).getByLabel("Its title").focus();
  await page.keyboard.type("  Merger with a rival ");
  await page.keyboard.press("Tab");
  await page.keyboard.type("We buy our rival in May 2027 <b>for</b> 9 million.");
  await page.keyboard.press("Tab"); // Acme Corp
  await page.keyboard.press("Tab");
  await page.keyboard.press("Space");
  await expect(form(page).getByRole("button", { name: "Beta Bank" })).toHaveAttribute("aria-pressed", "true");
  await expect(form(page).getByRole("button", { name: "Acme Corp" })).toHaveAttribute("aria-pressed", "false");
  await page.keyboard.press("Tab"); // Everybody
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(form(page).getByRole("button", { name: "Analysts" })).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Tab"); // Cleared only
  await page.keyboard.press("Tab");
  await expect(form(page).getByRole("button", { name: "Add it" })).toBeFocused();
  await page.keyboard.press("Enter");

  await expect(page.locator("#told")).toHaveText("Your document goes along with each question now: Merger with a rival.");
  await expect(note(page)).toContainText("It belongs to Beta Bank. Analysts and cleared people may read it.");
  // the question that stood there was about something else, so the next letter replaces it
  await expect(box(page)).toBeFocused();
  await page.keyboard.type("Whom do we buy?");
  await page.keyboard.press("Enter");
  const own_document = { title: "Merger with a rival", text: "We buy our rival in May 2027 <b>for</b> 9 million.", company: "beta_bank", role: "analyst" };
  await expect.poll(() => sent).toEqual([{ question: "Whom do we buy?", own_document }]);

  await note(page).getByRole("button", { name: "Remove your document" }).focus();
  await page.keyboard.press("Enter");
  await expect(note(page)).toBeHidden();
  await expect(opener(page)).toBeFocused();
  await expect(page.locator("#told")).toHaveText("Your document is removed.");
  await box(page).press("Enter");
  await expect.poll(() => sent.length).toBe(2);
  expect(sent[1]).toEqual({ question: "Whom do we buy?" });
  // and it is really gone, not only out of sight
  await opener(page).click();
  await expect(form(page).getByLabel("Its text")).toHaveValue("");
});

test("it can be changed, and thinking better of it changes nothing", async ({ page }) => {
  const sent = await listen(page);
  await page.goto("/");
  await addTheExample(page);
  const change = note(page).getByRole("button", { name: "Change your document" });
  await change.click();
  await expect(form(page).getByLabel("Its text")).toHaveValue(example.text);
  await form(page).getByRole("button", { name: "Beta Bank" }).click();
  await form(page).getByRole("button", { name: "Cancel" }).click();
  await expect(note(page)).toContainText("It belongs to Acme Corp.");
  await change.click();
  await expect(form(page).getByRole("button", { name: "Acme Corp" })).toHaveAttribute("aria-pressed", "true");
  await form(page).getByRole("button", { name: "Everybody" }).click();
  await form(page).getByRole("button", { name: "Add it" }).click();
  await expect(note(page)).toContainText("Everybody there may read it.");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect.poll(() => sent[0]?.own_document).toEqual({ ...mine, role: "public" });
});

test("what is too long or too short is said, and never cut off in silence", async ({ page }) => {
  await page.goto("/");
  await opener(page).click();
  const text = form(page).getByLabel("Its text");
  const complaint = () => text.evaluate((field) => /** @type {HTMLTextAreaElement} */ (field).validationMessage);
  await form(page).getByLabel("Its title").fill("Long");
  await text.fill("x".repeat(3412));
  await expect(form(page)).toContainText("3,412 of 3,000 characters: 412 too many");
  await form(page).getByRole("button", { name: "Add it" }).click();
  await expect(form(page)).toBeVisible();
  expect(await complaint()).toBe("Please shorten it by 412 characters.");
  await expect(text).toHaveValue("x".repeat(3412));
  await text.fill("Too short.");
  await form(page).getByRole("button", { name: "Add it" }).click();
  expect(await complaint()).toBe("Please write at least 20 characters.");
  await text.fill("x".repeat(3000));
  await form(page).getByRole("button", { name: "Add it" }).click();
  await expect(note(page)).toContainText("Long");
});

test("the page loads nothing of it before somebody wants it", async ({ page }) => {
  /** @type {string[]} */
  const loaded = [];
  page.on("request", (request) => loaded.push(new URL(request.url()).pathname));
  await page.goto("/");
  await page.locator("#library").scrollIntoViewIfNeeded();
  await expect(page.locator("#count")).not.toBeEmpty();
  expect(loaded.filter((path) => /mine|example/.test(path))).toEqual([]);
  await opener(page).click();
  await expect(form(page)).toBeVisible();
  expect(loaded.filter((path) => /mine|example/.test(path))).toEqual(["/static/mine.js", "/static/example.js"]);
});

test("if it doesn't load, the button says so and can be pressed again", async ({ page }) => {
  await page.route("**/mine.js", (route) => route.abort(), { times: 1 });
  await page.goto("/");
  await opener(page).click();
  const again = page.getByRole("button", { name: "That didn't load. Try again" });
  await expect(again).toBeVisible();
  await again.click();
  await form(page).getByRole("button", { name: "Cancel" }).click();
  await expect(opener(page)).toBeFocused();
});

test("where the server takes none, the page doesn't offer it", async ({ page }) => {
  await page.route(/\/$/, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).replace(" data-own-document", "") });
  });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "As both companies", exact: true })).toBeVisible();
  await expect(opener(page)).toBeHidden();
});

test("an answer that may quote it isn't kept with a yes or no, on your own computer either", async ({ page }) => {
  await page.route(/\/$/, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).replace("data-hosted ", "") });
  });
  await page.goto("/");
  await addTheExample(page);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  const sent = page.waitForRequest("**/demo/helpful");
  await page.getByRole("article", { name: "The answer" }).getByRole("button", { name: "No", exact: true }).click();
  expect((await sent).postDataJSON()).toEqual({ run_id: expect.stringMatching(/^run_/), helpful: false });
});

test.describe("on a small phone", () => {
  const { isMobile, hasTouch, deviceScaleFactor, userAgent } = devices["iPhone 13"];
  test.use({ viewport: { width: 320, height: 568 }, isMobile, hasTouch, deviceScaleFactor, userAgent });

  test("the form fits, and everything in it can be reached", async ({ page }) => {
    await page.goto("/");
    await opener(page).tap();
    const { width, x } = (await form(page).boundingBox()) ?? { width: 0, x: 0 };
    expect(x).toBeGreaterThan(0);
    expect(x + width).toBeLessThan(320);
    await form(page).getByRole("button", { name: "Put in an example" }).tap();
    await expect(form(page).getByRole("button", { name: "Add it" })).toBeInViewport({ ratio: 1 });
    expect(await form(page).evaluate((node) => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(0);
    await form(page).getByRole("button", { name: "Add it" }).tap();
    await page.getByRole("button", { name: "As both companies", exact: true }).tap();
    await expect(page.getByRole("article", { name: "Acme Corp" })).toContainText("US$48.6 million");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });
});
