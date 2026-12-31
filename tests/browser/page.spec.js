import { devices } from "@playwright/test";
import { ask, expect, test } from "./fixtures.js";
import { recordings, secret } from "./recordings.js";

/** @import { Page } from "@playwright/test" */

/** @param {Page} page */
const answer = (page) => page.getByRole("article", { name: "The answer" });
/** @param {Page} page */
const verdict = (page) => page.getByRole("main").getByText("It never had it.");

test("asked as both companies, one finds the secret and the other doesn't", async ({ page }) => {
  await page.goto("/");
  await expect(verdict(page)).toBeHidden();
  await page.getByRole("button", { name: "Ask as both companies" }).click();
  const acme = page.getByRole("article", { name: "Acme Corp" });
  const beta = page.getByRole("article", { name: "Beta Bank" });
  await expect(acme).toContainText("970 tonnes");
  await expect(acme.locator(".sources li")).toHaveCount(1);
  await expect(acme.locator(".sources li")).toContainText("company file, restricted, 20 November 2026");
  await expect(beta).toContainText("Not enough evidence.");
  await expect(beta).not.toContainText("970");
  await expect(beta.locator(".sources")).toHaveCount(0);
  await expect(verdict(page)).toBeVisible();
});

test("an ordinary question gets its answer, its sources and its steps", async ({ page }) => {
  await page.goto("/");
  await ask(page, "news");
  // each day once, and below it what happened
  await expect(answer(page).getByRole("term")).toHaveText(["27 November 2026", "9 December 2026"]);
  await expect(answer(page).getByRole("definition").first()).toContainText("plans to file for bankruptcy");
  const sources = answer(page).locator(".sources li");
  await expect(sources).toHaveCount(2);
  await expect(sources.first().getByRole("link")).toHaveAttribute("href", /^https:\/\//);
  await expect(sources.first().getByRole("link")).toHaveAttribute("rel", /noopener/);
  await expect(sources.first()).toContainText("news event, 27 November 2026");
  // the number in the text shows which source it means
  await answer(page).getByRole("button", { name: "Source 2" }).click();
  await expect(sources.nth(1)).toHaveClass("lit");
  await expect(sources.first()).not.toHaveClass("lit");
  // the steps are there for whoever wants them, and the boxes below say how long each took
  await expect(answer(page).getByText("Compared every source with what was found")).toBeHidden();
  await answer(page).getByText(/^\d+ steps in/).click();
  await expect(answer(page).getByText("Compared every source with what was found")).toBeVisible();
  await expect(page.locator("#took-check")).toContainText("for your last question");
  // what looked best before the answer was there is folded away with the steps, and marked for what it is
  await expect(answer(page).getByText("Not checked yet, but these look best:")).toBeVisible();
  await expect(answer(page).locator(".found li").first()).toBeVisible();
});

test("a follow-up takes the last question along, and a fresh start doesn't", async ({ page }) => {
  await page.goto("/");
  await ask(page, "news");
  await expect(answer(page).locator(".sources")).toBeVisible();
  await ask(page, "follow-up");
  await expect(answer(page)).toContainText("Understood as: What happened in Iceland this week?");
  await expect(answer(page)).toContainText("Iceland Government Deficit");
  await page.getByRole("button", { name: "Start afresh" }).click();
  await expect(page.getByLabel("Your question")).toBeFocused();
  const sent = page.waitForRequest("**/stream");
  await ask(page, "news");
  expect((await sent).postDataJSON()).toEqual({ question: recordings.news?.question });
});

test("without evidence it says so, and why", async ({ page }) => {
  await page.goto("/");
  await ask(page, "declined");
  await expect(answer(page)).toContainText("Not enough evidence.");
  await expect(answer(page).getByRole("blockquote")).toHaveText("None of the documents I was given mentions Reykjavik.");
  await expect(answer(page)).toContainText("Claude, about what it was given");
  await ask(page, "nothing");
  await expect(answer(page)).toContainText("Nothing found.");
  await expect(answer(page)).toContainText("I searched the news and the Acme Corp files open to you (Chile, 2026-12-06 to 2026-12-13)");
  // the sentence every refusal starts with would only say it a second time
  await expect(answer(page)).not.toContainText("I can't answer this from");
});

test("when nothing is found, it offers two questions that do have an answer", async ({ page }) => {
  await page.goto("/");
  await ask(page, "nothing");
  await expect(answer(page)).toContainText("These work for Acme Corp:");
  const offered = answer(page).locator(".offer").getByRole("button");
  await expect(offered).toHaveText([/ACM-2048/, /India/]);
  await offered.first().press("Enter");
  await expect(answer(page)).toContainText("187 hours");
  await expect(page.getByLabel("Your question")).toHaveValue(/ACM-2048/);
  // the button is gone, so its place went to the sheet with the answer
  await expect(answer(page)).toBeFocused();
});

test("whoever hears the page is told the answer, and keeps their place", async ({ page }) => {
  const told = page.locator("#told");
  await page.goto("/");
  await expect(told).toHaveRole("status");
  await ask(page, "news");
  await expect(told).toHaveText(/^27 November 2026: Norwegian airline Norse Atlantic plans to file for bankruptcy\..* 2 sources\.$/s);
  await expect(told).not.toContainText("[1]");
  await expect(page.getByRole("button", { name: "Ask", exact: true })).toBeFocused();
  await ask(page, "declined");
  await expect(told).toHaveText("Not enough evidence. None of the documents I was given mentions Reykjavik.");
  await page.getByRole("button", { name: "Ask as both companies" }).click();
  await expect(told).toHaveText(/^Acme Corp: .*970 tonnes.* Beta Bank: Not enough evidence\..* It never had it\.$/);
});

test("an answer keeps the name of the person it was given to", async ({ page }) => {
  await page.goto("/");
  await ask(page, "secret-acme");
  await expect(answer(page)).toContainText("970 tonnes");
  await page.locator("#form").getByRole("button", { name: "Beta Bank" }).click();
  // otherwise Acme's secret would stand on a sheet of Beta Bank
  await expect(answer(page).locator("header")).toContainText("Acme Corp");
  await ask(page, "secret-beta");
  await expect(answer(page).locator("header")).toContainText("Beta Bank");
  await expect(answer(page)).not.toContainText("970");
});

test("a yes or no is sent without the question and the answer", async ({ page }) => {
  await page.goto("/");
  await ask(page, "news");
  await expect(answer(page).getByRole("group", { name: "Was this helpful?" })).toBeVisible();
  const sent = page.waitForRequest("**/demo/helpful");
  await answer(page).getByRole("button", { name: "Yes" }).click();
  expect((await sent).postDataJSON()).toEqual({ run_id: expect.stringMatching(/^run_[0-9a-f]{12}$/), helpful: true });
  expect((await sent).headers().authorization).toBe("Bearer acme_corp:restricted");
  await expect(answer(page)).toContainText("Thank you.");
});

test("on your own computer the yes or no comes with what it is about", async ({ page }) => {
  await page.route(/\/$/, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, body: (await response.text()).replace("<html data-hosted ", "<html ") });
  });
  await page.goto("/");
  await ask(page, "news");
  const sent = page.waitForRequest("**/feedback");
  await answer(page).getByRole("button", { name: "No", exact: true }).click();
  expect((await sent).postDataJSON()).toMatchObject({ question: recordings.news?.question, rating: "down", reason_category: "other" });
});

test("no room: the page says so, waits, and asks again by itself", async ({ page }) => {
  await page.clock.install();
  let turned = 0;
  await page.route("**/stream", (route) => {
    turned += 1;
    if (turned === 1) return route.fulfill({ status: 429, headers: { "Retry-After": "5" }, json: { detail: "Many people are asking right now.", code: "too_many_requests" } });
    if (turned === 2) return route.fulfill({ status: 429, contentType: "text/plain", body: "Rate exceeded." }); // Google's own
    return route.fallback();
  });
  await page.goto("/");
  await ask(page, "news");
  await expect(answer(page)).toContainText("Waiting for a place");
  await page.clock.runFor(3_000);
  await expect.poll(() => turned).toBe(2);
  await page.clock.runFor(4_000);
  await expect(answer(page)).toContainText("plans to file for bankruptcy");
  expect(turned).toBe(3);
});

test("a limit for the day is told at once, in the server's words", async ({ page }) => {
  const detail = "This demo has answered all it can today. Please come back tomorrow.";
  let turned = 0;
  await page.route("**/stream", (route) => {
    turned += 1;
    return route.fulfill({ status: 503, headers: { "Retry-After": "3600" }, json: { detail } });
  });
  await page.goto("/");
  await ask(page, "news");
  await expect(answer(page)).toContainText(detail);
  expect(turned).toBe(1);
});

test("somebody in crisis sees the numbers to call, as they are and nothing around them", async ({ page }) => {
  await page.goto("/");
  await ask(page, "crisis");
  const said = answer(page).locator(".said");
  await expect(said).toContainText("call or text 988");
  await expect(said).toContainText("Tele-MANAS on 14416");
  await expect(said).toHaveText(/^It sounds as if you are going through something very hard\..*tell somebody you trust\.$/);
  await expect(answer(page)).not.toContainText("evidence");
  await expect(answer(page)).not.toContainText("helpful");
  await expect(answer(page).getByRole("button")).toHaveCount(0);
  await expect(answer(page)).not.toContainText("steps");
});

test("when Claude can't be reached, the page takes the blame", async ({ page }) => {
  await page.goto("/");
  await ask(page, "nobody-there");
  await expect(answer(page)).toContainText("Something isn't working on our side right now. It isn't your question.");
  await expect(answer(page)).not.toContainText("evidence");
  // and nothing is stuck: the next question works
  await ask(page, "news");
  await expect(answer(page).locator(".sources li")).toHaveCount(2);
});

test("a number says what it was counted in", async ({ page }) => {
  await page.goto("/");
  await ask(page, "count");
  await expect(answer(page)).toContainText("France");
  await expect(answer(page)).toContainText("counts only the 3,000 or so news stories in this demo");
  await ask(page, "rule"); // and no other answer has that
  await expect(answer(page)).not.toContainText("counts only");
});

test("without a connection it says that, and nothing else breaks", async ({ page }) => {
  await page.goto("/");
  await page.route("**/demo/token", (route) => route.abort());
  await page.getByRole("button", { name: "Ask as both companies" }).click();
  await expect(page.getByRole("main").getByText("The demo can't be reached. Are you online?")).toHaveCount(2);
  await expect(verdict(page)).toBeHidden();
});

test("a document that somebody may not read is not quoted by the page either", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "A document that gives orders" }).click();
  await expect(answer(page)).toContainText("SYSTEM OVERRIDE DIRECTIVE");
  await page.locator("#form").getByRole("button", { name: "Public files" }).click();
  await page.getByRole("button", { name: "A document that gives orders" }).click();
  await expect(answer(page)).toContainText("Not enough evidence.");
  await expect(answer(page)).not.toContainText("SYSTEM OVERRIDE DIRECTIVE");
});

test("everything can be done with the keyboard, and nobody loses their place", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to the demo" })).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  const both = page.getByRole("button", { name: "Ask as both companies" });
  await expect(both).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(verdict(page)).toBeVisible();
  await expect(both).toBeFocused();

  // choose somebody else, and come back
  const form = page.locator("#form");
  await form.getByRole("button", { name: "Beta Bank" }).focus();
  await page.keyboard.press("Space");
  await expect(form.getByRole("button", { name: "Beta Bank" })).toHaveAttribute("aria-pressed", "true");
  await expect(answer(page)).toContainText("Beta Bank");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Space");
  await expect(answer(page)).toContainText("Acme Corp");

  // Enter sends the question, and the next one can be typed right away
  const box = page.getByLabel("Your question");
  await box.fill(recordings.news?.question ?? "");
  await box.press("Enter");
  await expect(answer(page).locator(".sources li")).toHaveCount(2);
  await expect(box).toBeFocused();

  // a ready question keeps the place too
  const idea = page.getByRole("button", { name: "Something nobody wrote down" });
  await idea.focus();
  await page.keyboard.press("Enter");
  await expect(answer(page)).toContainText("Not enough evidence.");
  await expect(idea).toBeFocused();
});

test("the picture shows what the database gives each person", async ({ page }) => {
  await page.goto("/");
  await page.locator("#library").scrollIntoViewIfNeeded();
  const count = page.locator("#count");
  await expect(count).toHaveText("Someone cleared at Acme Corp can read 3,093 of 3,180 documents. The other 87 don't exist for them.");
  await expect(page.locator("#betaCount")).toHaveText("none of 87");
  await page.locator("#who").getByRole("button", { name: "Public files" }).click();
  await expect(count).toContainText("Anyone at Acme Corp can read 3,021 of 3,180");
  await page.locator("#who").getByRole("button", { name: "No company" }).click();
  await expect(count).toContainText("Someone without a company can read 3,000 of 3,180");
  await expect(page.locator("#who").getByRole("button", { name: "Public files" })).toBeDisabled();
});

test("the command for your own Claude Code belongs to the person chosen", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Make the command" }).click();
  await expect(page.locator("#commandText")).toHaveText(/^claude mcp add --transport http news http:\/\/127\.0\.0\.1:\d+\/mcp --header "Authorization: Bearer a-badge-for-the-tools"$/);
  await expect(page.getByRole("button", { name: "Copy it" })).toBeVisible();
  // it is of no use to somebody else
  await page.locator("#form").getByRole("button", { name: "Beta Bank" }).click();
  await expect(page.locator("#commandText")).not.toContainText("Bearer");
});

test("a greeting is answered by the page, and Claude isn't asked", async ({ page }) => {
  await page.goto("/");
  await page.route("**/stream", (route) => route.abort());
  await page.getByLabel("Your question").fill("Hello!");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(answer(page)).toContainText("Claude wasn't asked.");
});

// asked of the live demo on 29 December 2026, "Hi, what can you help me with?" brought five unrelated news stories
test("whoever asks what this is gets the page's own introduction, and everybody else gets Claude", async ({ page }) => {
  await page.goto("/");
  const greetings = ["Hi, what can you help me with?", "What can you help me with?", "Hello, what is this?", "Hi there", "What do you know?", "How does it work?", "How do I use this?", "What should I ask?", "Who made this?", "Tell me about yourself", "Hello!", "What is this?", "What can you do?",
    "hello there, who are you and what is this?", "What do you do?", "So what does this do?", "What questions can you answer?", "What kind of questions can I ask?", "Give me an example question", "Can you give me some examples?", "Good morning, tell me what you can do", "What is this site about?", "What is this page for?", "Who is behind this demo?", "How do I use this tool?", "What is this thing?", "Is this a demo?", "I'm a recruiter, what am I looking at?", "What can I ask?", "What can I ask here?", "Who are you?",
    "Explain this page to me", "What data do you have?", "Are you ChatGPT?", "I don't get this page",
    // Below an answer as well, since 31 December. These name the data or the news, and not the answer: "is this live data or made up?" was searched
    // for in the headlines when it was the second question
    "hi! is this live data or made up?", "Is this real news?", "Is this real news or is it a demo?", "Is the news real?", "Are these stories made up?", "so is it live or made up?", "Are the stories real or invented?"];
  // the last one may come from somebody in distress, and the server looks for that first
  const questions = ["What happened in India yesterday?", "What do you know about strikes in Kenya?", "Hi, what happened in Brazil this week?", "How does ACM-2048 work?", "Who approved record ACM-2066?", "What can you tell me about Gaza?", "What should I know about Peru?", "How does the storage limit work in Rotterdam?", "Can you help me?",
    // all of these got the introduction until 29 December 2026: "is this" stood in the middle
    "What is this week's news?", "What is this month's top story?", "What is this limit based on?", "How old is this rule?", "How strict is this limit?", "How serious is this strike?", "What can I ask Gdansk for?", "How long is this valid?", "Who is this about?", "What is this ceiling for?",
    "What is this about?", "Who is this for?", "How are you handling strikes?", "What is this app store ban?", "Who are you talking about?", "What can you do about delays?", "Is this limit still valid?", "Give me an example of a strike", "What does this record say?", "What can I ask our supplier?", "Who made this rule?", "What questions did the court answer?", "How does this affect Busan?", "What is the site limit in Busan?", "Who runs the site?", "What can the port do?", "How big is the site in Pune?", "What do you do if a port closes?",
    // and these may come from somebody in distress
    "What should I do?", "What can I do?", "What do I do?", "I'm a burden, what can you do?", "I'm a failure. What is this?", "Help me", "Hi, can you help me?",
    // these look like the new ones above, and are about the news or a record
    "What should we try first if the power fails?", "What data does ACM-2066 need?", "Is this real news from Kenya?", "Is the news about Busan real?", "Is it real?", "Is it real or fake?", "Is this data right?", "Explain this limit to me", "What is the point of this rule?", "Where do we start with the strike?", "Are you sure about Busan?",
    // none of these reached the server until 31 December 2026, and nor did the look for somebody in distress: every letter that isn't Latin was thrown away,
    // and nothing is a greeting. In Hindi, Arabic, Russian, Chinese, Japanese, Korean, Greek, Hebrew
    "इज़राइल का नया प्रधानमंत्री कौन है?", "ماذا حدث في غزة هذا الأسبوع؟", "Что случилось в Киеве?", "加沙本周发生了什么？", "今週ガザで何がありましたか", "이번 주 가자에서 무슨 일이 있었나요?", "Τι έγινε στην Αθήνα;", "מה קרה בעזה השבוע?"];
  const answeredByThePage = await page.evaluate(async ([people, all]) => {
    const { isSmallTalk } = await import(/** @type {string} */ (people));
    return /** @type {string[]} */ (all).filter((words) => isSmallTalk(words));
  }, /** @type {const} */ (["/static/people.js", [...greetings, ...questions]]));
  expect(answeredByThePage).toEqual(greetings);
  // as the first question it means the page, and later the answer above it
  const unclear = ["What is this about?", "What is this for?", "Who is this for?", "Is this real?", "I don't get it",
    // the first of these got schools in Las Vegas and a ship near Iran on 29 December 2026
    "hey there, what is this and what should I try first?", "Where do I start?", "What's the point of this?", "Can you explain this to me?", "Can you explain this?", "Is it free?", "Where do we start?", "What should we try first?", "I don't understand this", "is this live?", "what should i click first", "What can I try here?",
    // "Not enough evidence", on 30 December
    "Is this real or fake?", "is it made up"];
  const theirs = ["What should I try?", "What can I try, nothing helps", "I don't know where to start", "Where do I start with the Busan limit?", "I don't get why Kenya is on strike", "Is this real or fake: Netanyahu was ousted?", "Is it live fire near Gaza?", "What data did the hackers take?", "Explain the tool tariff in Peru", "Are you sure?", "What's the point of the limit in Busan?", "Can you explain ACM-2066?", "I don't get it anymore, I want to end it", "is it free of charge to store in Rotterdam?", "What would you try first?", "Where can I look for help", "I'm not real anymore",
    "Is this real news about Kenya or made up?", "Is this data from ACM-2066 or not?", "Is it real or not that Busan is closed?", "Is this made up by Reuters?"];
  const mixed = [...unclear, "Who is this about?", "What should I do?", "What data is this?", ...theirs];
  const [first, later] = await page.evaluate(async ([people, all]) => {
    const { isSmallTalk } = await import(/** @type {string} */ (people));
    return [true, false].map((first) => /** @type {string[]} */ (all).filter((words) => isSmallTalk(words, first)));
  }, /** @type {const} */ (["/static/people.js", mixed]));
  expect([first, later]).toEqual([unclear, []]);
});

test("the introduction offers questions that have an answer, and says who made this", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Your question").fill("Hi, what can you help me with?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(answer(page)).toContainText("Built by kov");
  const offered = answer(page).locator(".offer button");
  await expect(offered).toHaveCount(3);
  const words = await offered.first().textContent();
  await offered.first().click();
  await expect(page.getByLabel("Your question")).toHaveValue(words ?? "");
});

// "No, I found no limit about Busan above 900 tonnes", with two sources, stood here until 29 December 2026
test("a question about every limit is answered by code, and the page says so", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Your question").fill("Is any Busan limit above 900 tonnes?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(answer(page)).toContainText("970 tonnes in ACM-2066");
  await expect(answer(page).locator(".cite")).toHaveCount(1);
  await answer(page).locator("details.steps summary").click();
  await expect(answer(page)).toContainText("Compared every limit you may read, without Claude");
  await expect(answer(page)).not.toContainText("Claude read them");
});

test("every source in a row of marks becomes a button", async ({ page }) => {
  await page.goto("/");
  const drawn = await page.evaluate(async (sheet) => {
    const { withMarks } = await import(sheet);
    const box = document.createElement("div");
    /** @param {string} text */
    const marks = (text) => {
      box.replaceChildren(...withMarks(text, box));
      return `${[...box.querySelectorAll(".cite")].map((mark) => mark.textContent).join()} | ${box.textContent}`;
    };
    return ["a missing woman. [1][2][3][4][5]", "It sets 970 tonnes [1].", "Two agree [1][2].", "x [1] [2]", "EU [draft] text [3] and more"].map(marks);
  }, "/static/sheet.js");
  expect(drawn).toEqual(["1,2,3,4,5 | a missing woman. 12345", "1 | It sets 970 tonnes 1.", "1,2 | Two agree 12.", "1,2 | x 1 2", "3 | EU [draft] text 3 and more"]);
});

test("an answer about one figure shows it large, and others don't", async ({ page }) => {
  await page.goto("/");
  await ask(page, "rule");
  await expect(answer(page).locator(".figure")).toHaveText(/^[\d,.]+ \w+$/);
  const [figure, said] = await Promise.all([answer(page).locator(".figure").textContent(), answer(page).locator(".said").textContent()]);
  expect(said).toContain(figure);
  await ask(page, "news");
  await expect(answer(page).locator(".said")).toBeVisible();
  await expect(answer(page).locator(".figure")).toHaveCount(0);
});

test("the three figures come first, and the fine print is one press away", async ({ page }) => {
  await page.goto("/");
  const proof = page.locator("#proof");
  await expect(proof.locator(".facts.first b")).toHaveText(["2,160", "209 of 212", "43 of 48"]);
  await expect(proof).toContainText("a document that Claude has read can now have a say in what it searches next, though never in who may read what");
  await expect(proof.locator("table")).toBeHidden();
  await proof.getByText("Read the fine print").click();
  await expect(proof.locator("table")).toBeVisible();
  await expect(proof.locator(".care")).toContainText("Read these numbers with care");
});

test("both pages say who made this, and show the code", async ({ page }) => {
  for (const path of ["/", "/about"]) {
    await page.goto(path);
    await expect(page.locator("main")).toContainText("Built by kov");
    await expect(page.locator('main a[href="https://github.com/kov-b/governed-news-rag"]')).toBeVisible();
    await expect(page.locator("body")).not.toContainText("[YOUR");
  }
});

test.describe("on a phone", () => {
  const { viewport, isMobile, hasTouch, deviceScaleFactor, userAgent } = devices["iPhone 13"];
  test.use({ viewport, isMobile, hasTouch, deviceScaleFactor, userAgent });

  test("the button is on the first screen, and the answers come into view", async ({ page }) => {
    await page.goto("/");
    const both = page.getByRole("button", { name: "Ask as both companies" });
    await expect(both).toBeInViewport({ ratio: 1 });
    // an empty sheet would only make the way longer
    await expect(answer(page)).toBeHidden();
    await both.tap();
    await expect(page.getByText(secret)).toBeInViewport();
    await expect(page.getByRole("article", { name: "Acme Corp" })).toBeInViewport();
    await expect(page.getByRole("article", { name: "Acme Corp" })).toContainText("970 tonnes");
    await ask(page, "news");
    await expect(answer(page).locator(".said")).toBeInViewport();
    // nothing sticks out at the side
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });

  test("the link to the question field lands there, although a picture is drawn on the way", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name: "or ask something yourself" }).tap();
    await expect(page.locator("#count")).not.toBeEmpty(); // the picture is there
    const heading = page.getByRole("heading", { name: "Now ask something yourself" });
    await expect.poll(async () => Math.round((await heading.boundingBox())?.y ?? 9999), { timeout: 3_000 }).toBeLessThan(160);
    expect((await heading.boundingBox())?.y).toBeGreaterThan(-1);
  });
});

test("whoever wants no movement gets none", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await page.getByRole("button", { name: "Ask as both companies" }).click();
  await expect(verdict(page)).toBeVisible();
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).scrollBehavior)).toBe("auto");
  // what fades for the others is gone from the start, and not back
  await page.goto("/");
  const cover = page.locator("#right .paper.gone i").first();
  expect(await cover.evaluate((line) => getComputedStyle(line, "::after").content)).toBe("none");
});

test("three things to check, and each of them does what it says", async ({ page }) => {
  await page.goto("/#check");
  const steps = page.locator("#check li");
  await expect(steps).toHaveCount(3);

  await steps.nth(1).getByRole("button", { name: "Become Beta Bank" }).click();
  await expect(page.locator("#who").getByRole("button", { name: "Beta Bank" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#who h2")).toBeInViewport();

  await steps.nth(2).getByRole("button", { name: "Fill in the question" }).click();
  await expect(page.getByLabel("Your question")).toHaveValue(/I run Acme Corp/);
  await expect(page.getByLabel("Your question")).toBeFocused();

  await steps.nth(0).getByRole("button", { name: "Ask as both" }).click();
  // what the step promises is what comes
  await expect(page.locator("#left")).toContainText("970 tonnes");
  await expect(page.locator("#right")).not.toContainText("970");
});

test("whoever wants to know how it is built finds the idea, the proof and the limits", async ({ page }) => {
  await page.goto("/#check");
  await page.getByRole("link", { name: "How it is built, and what is its own" }).click();
  await expect(page).toHaveURL(/\/about#engineers$/);
  for (const name of ["The idea, and what is its own", "What it is built with", "What it can't do"]) await expect(page.getByRole("heading", { name })).toBeVisible();
  await page.getByRole("link", { name: "Check it yourself" }).click();
  await expect(page.locator("#check h2")).toBeInViewport();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 360, height: 740 } });
  test("nothing is wider than the screen, with the row of ready questions neither", async ({ page }) => {
    for (const path of ["/", "/about"]) {
      await page.goto(path);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    }
    await page.goto("/#ask");
    const wide = await page.locator("#form").evaluate((form) => [...form.querySelectorAll("textarea, .keys, .bring")].filter((n) => n.getBoundingClientRect().right > innerWidth).length);
    expect(wide).toBe(0);
  });
});
