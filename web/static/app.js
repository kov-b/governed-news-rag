// The page: choosing a person, asking, and what else can be pressed.

/** @import { Company, Role } from "../types" */

import { $, calm, develop, dissolve, inOnePiece, make, wait } from "./basics.js";
import { companies, hasCompany, ideas, identity, inks, isSmallTalk, mayRead, orders, person, roles } from "./people.js";
import { post, signIn } from "./server.js";
import { ask, empty } from "./sheet.js";

const question = /** @type {HTMLTextAreaElement} */ ($("question"));
let busy = false;
let drawLibrary = () => {};

// The server keeps no conversations. So the page remembers what each person asked last, until it is closed, and sends it
// along: "And the day before?" needs it. Only questions. An answer repeats what stands in documents, and nothing from a
// document may decide what is searched for.
/** @type {Map<string, string[]>} */
const asked = new Map();

// ---------- who is asking ----------
const template = /** @type {HTMLTemplateElement} */ ($("chooserTemplate"));
for (const place of document.querySelectorAll("[data-chooser]")) {
  place.append(template.content.cloneNode(true));
  const [company, role] = place.querySelectorAll(".keys");
  for (const [value, text] of /** @type {[Company, string][]} */ (Object.entries(companies))) {
    const button = make("button", { type: "button", textContent: text });
    button.dataset.company = value;
    button.dataset.ink = inks[value];
    button.addEventListener("click", () => { person.company = value; showPerson(); });
    company?.append(button);
  }
  for (const [value, text] of /** @type {[Role, string][]} */ (Object.entries(roles))) {
    const button = make("button", { type: "button", textContent: text });
    button.dataset.role = value;
    button.addEventListener("click", () => { person.role = value; showPerson(); });
    role?.append(button);
  }
}

function showPerson() {
  const { company, role } = person;
  for (const button of /** @type {NodeListOf<HTMLButtonElement>} */ (document.querySelectorAll(".keys button"))) {
    const its = button.dataset;
    button.setAttribute("aria-pressed", String(its.company ? its.company === company : hasCompany() && its.role === role));
    if (its.role) {
      button.disabled = !hasCompany();
      its.ink = inks[company];
    }
  }
  if (!busy) {
    $("own").dataset.ink = inks[company];
    $("ownName").textContent = companies[company];
    $("ownMay").textContent = hasCompany() ? mayRead[role] : "news only";
  }
  $("toolsName").textContent = hasCompany() ? `${companies[company]}, ${mayRead[role]}` : "somebody without a company";
  $("commandText").textContent = "claude mcp add --transport http news …";
  $("copy").hidden = true;
  showIdeas();
  $("context").hidden = !asked.has(identity());
  if (!question.value && !asked.size) question.value = ideas[company][0]?.[1] ?? "";
  drawLibrary();
}

/** The ready questions. Drawn anew only for another company: whoever has just pressed one stays where they are. */
function showIdeas() {
  const { company } = person;
  if ($("ideas").dataset.company === company) return;
  $("ideas").dataset.company = company;
  $("ideas").replaceChildren(
    ...ideas[company].map(([text, words]) => {
      const button = make("button", { type: "button", textContent: text });
      button.addEventListener("click", () => {
        if (busy) return;
        question.value = words;
        askOwn(true);
      });
      return button;
    }),
  );
  setBusy(busy);
}

// ---------- asking ----------
/**
 * One question at a time. The buttons only say that they can't be used now: switched off (`disabled`), the one that was
 * just pressed would lose the keyboard's place.
 * @param {boolean} on
 */
function setBusy(on) {
  busy = on;
  for (const button of document.querySelectorAll("#both, #askButton, #askBoth, #ideas button")) button.ariaDisabled = on ? "true" : null;
}

/** @param {HTMLElement} node */
function bring(node) {
  const { top } = node.getBoundingClientRect();
  if (top > -40 && top < innerHeight * 0.45) return;
  node.scrollIntoView({ block: "start", behavior: calm.matches ? "auto" : "smooth" });
}

/**
 * The same question from both companies, at the same moment.
 * @param {string} words
 * @param {string[]} [earlier]
 */
async function askBoth(words, earlier) {
  if (busy || !words) return;
  setBusy(true);
  $("verdict").hidden = true;
  dissolve($("secret"));
  $("secretQuestion").replaceChildren(...inOnePiece(words));
  bring($("stage"));
  const [acme, beta] = await Promise.all([
    ask($("left"), "acme_corp:restricted", words, earlier),
    ask($("right"), "beta_bank:restricted", words, earlier),
  ]);
  if (!acme.failed && !acme.declined && beta.declined) {
    $("verdict").hidden = false;
    develop($("verdict"));
    develop($("secret"), ["50", "35", ""]);
  } else if (!acme.failed) {
    develop($("secret"), [""]);
  }
  setBusy(false);
}

/** Ask as the chosen person. The ready questions stand alone, so they begin anew. */
async function askOwn(anew = false) {
  const who = identity();
  const words = question.value.trim();
  if (busy || !words) return;
  showPerson();
  bring(innerWidth < 1020 ? $("own") : $("ask"));
  if (isSmallTalk(words)) return introduce($("own"));
  setBusy(true);
  if (anew) asked.delete(who);
  const { answer, citations, failed, inFull } = await ask($("own"), who, words, asked.get(who));
  if (!failed) asked.set(who, [...(asked.get(who) ?? []), inFull].slice(-3));
  // only for somebody whose answer comes from that document: nobody else may learn what is in it
  if (citations.some(({ title }) => title?.includes(orders.document)) && !orders.silent.test(answer)) {
    $("own").querySelector(".steps")?.before(make("p", { className: "aside" }, orders.text, make("q", { textContent: orders.quote }), orders.end));
  }
  setBusy(false);
  showPerson();
}

/** @param {HTMLElement} sheet */
function introduce(sheet) {
  empty(
    sheet,
    make("p", { className: "said short", textContent: "Hello. This is a demo of an assistant that has to respect who may read what." }),
    make("p", { className: "said", textContent: "It knows about 3,000 news stories from November and December 2026, and the files of two invented companies. Choose who you are, then ask about a country, an event or a record such as ACM-2048." }),
    make("p", { className: "why", textContent: "This is the page speaking. Claude wasn't asked." }),
  );
}

$("both").addEventListener("click", () => askBoth($("secretQuestion").textContent ?? ""));
$("askBoth").addEventListener("click", () => askBoth(question.value.trim(), asked.get(identity())));
$("anew").addEventListener("click", () => {
  asked.delete(identity());
  showPerson();
  question.value = "";
  question.focus();
});
$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  askOwn();
});
question.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  askOwn();
});

// ---------- the tools for your own Claude Code ----------
$("command").addEventListener("click", async () => {
  $("commandStatus").textContent = "";
  try {
    const reply = await post("/demo/tool-token", await signIn(identity()), {});
    const { access_token } = await reply.json();
    $("commandText").textContent = `claude mcp add --transport http news ${location.origin}/mcp --header "Authorization: Bearer ${access_token}"`;
    $("copy").hidden = false;
  } catch (error) {
    $("commandStatus").textContent = error instanceof Error ? error.message : String(error);
  }
});
$("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("commandText").textContent ?? "");
    $("commandStatus").textContent = "Copied. Paste it into a terminal.";
  } catch {
    getSelection()?.selectAllChildren($("commandText"));
    $("commandStatus").textContent = "Selected. Copy it with your keyboard.";
  }
});

// ---------- what waits until somebody gets there ----------
new IntersectionObserver(([entry], watcher) => {
  if (!entry?.isIntersecting) return;
  watcher.disconnect();
  // without the numbers there is no picture, and the rest of the page works as before
  import("./dots.js").then((dots) => { drawLibrary = dots.drawLibrary; drawLibrary(); }).catch(() => {});
}, { rootMargin: "0px 0px -15% 0px" }).observe($("library"));

if (!calm.matches) {
  // the bars grow when you get there
  const seen = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) if (isIntersecting) { target.classList.remove("unseen"); seen.unobserve(target); }
  }, { threshold: 0.6 });
  for (const row of $("results").children) { row.classList.add("unseen"); seen.observe(row); }
}

showPerson();
// You read the word once, then it goes.
Promise.all(["35", "50", "70"].map((n) => document.fonts.load(`1em "Redaction ${n}"`)))
  .then(() => wait(calm.matches ? 0 : 900))
  .then(() => { if (!busy && $("verdict").hidden) dissolve($("secret")); });
