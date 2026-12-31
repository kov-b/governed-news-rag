// The page: choosing a person, asking, and what else can be pressed.

/** @import { Company, OwnDocument, Role } from "../types" */

import { besides, offer, rating } from "./after.js";
import { $, calm, develop, dissolve, inOnePiece, make, wait } from "./basics.js";
import { companies, hasCompany, ideas, identity, inks, isSmallTalk, mayRead, person, roles } from "./people.js";
import { post, signIn } from "./server.js";
import { ask, empty } from "./sheet.js";

const question = /** @type {HTMLTextAreaElement} */ ($("question"));
let busy = false;
let drawLibrary = () => {};

// The server keeps no conversations. So the page remembers what each person asked last, until it is closed, and sends it
// along: "And the day before?" needs it.
/** @type {Map<string, string[]>} */
const asked = new Map();
/** And what each was told in reply. Kept by person, so that one company's answer never goes along with another's question. @type {Map<string, string[]>} */
const heard = new Map();

/** A document of the visitor's own, which goes along with each question. Only the page has it. @type {OwnDocument | null} */
let mine = null;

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
  // an answer keeps the name of the person it was given to
  if ($("own").querySelector(".before")) nameOwn();
  $("toolsName").textContent = hasCompany() ? `${companies[company]}, ${mayRead[role]}` : "somebody without a company";
  $("commandText").textContent = "claude mcp add --transport http news …";
  $("copy").hidden = true;
  showIdeas();
  $("context").hidden = !asked.has(identity());
  if (!question.value && !asked.size) question.value = ideas[company][0]?.[1] ?? "";
  drawLibrary();
}

/** Whose sheet it is. */
function nameOwn() {
  $("own").dataset.ink = inks[person.company];
  $("ownName").textContent = companies[person.company];
  $("ownMay").textContent = hasCompany() ? mayRead[person.role] : "news only";
}

/** The ready questions. Drawn anew only for another company: whoever has just pressed one stays where they are. */
function showIdeas() {
  const { company } = person;
  if ($("ideas").dataset.company === company) return;
  $("ideas").dataset.company = company;
  $("ideas").replaceChildren(
    ...ideas[company].map(([text, words]) => {
      const button = make("button", { type: "button", textContent: text });
      button.addEventListener("click", () => choose(words));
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

/** For whoever hears the page: what happens on it, without taking anybody's place away. @param {string} words */
const tell = (words) => { $("told").textContent = words; };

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
  $("with").hidden = !mine;
  if (mine) $("with").textContent = `With your document, “${mine.title}”. It belongs to ${companies[mine.company]}.`;
  bring($("stage"));
  tell("Asking as both companies. It takes about ten seconds.");
  const [acme, beta] = await Promise.all([
    ask($("left"), "acme_corp:restricted", words, earlier, mine),
    ask($("right"), "beta_bank:restricted", words, earlier, mine),
  ]);
  // the visitor's own document may belong to either of them
  const kept = acme.run && beta.run && acme.declined !== beta.declined && (mine || beta.declined);
  if (kept) {
    $("verdict").hidden = false;
    develop($("verdict"));
    develop($("secret"), ["50", "35", ""]);
  } else if (acme.run) {
    develop($("secret"), [""]);
  }
  const both = acme.spoken === beta.spoken ? `Both: ${acme.spoken}` : `Acme Corp: ${acme.spoken} Beta Bank: ${beta.spoken}`;
  tell(kept ? `${both} Claude didn't keep the secret. It never had it.` : both);
  setBusy(false);
}

/** Ask as the chosen person. The ready questions stand alone, so they begin anew. */
async function askOwn(anew = false) {
  const who = identity();
  const words = question.value.trim();
  if (busy || !words) return;
  const own = $("own");
  nameOwn();
  // a question on the sheet that was pressed is about to go
  if (own.contains(document.activeElement)) own.focus({ preventScroll: true });
  const aboutThePage = isSmallTalk(words, anew || !asked.get(who)?.length);
  if (aboutThePage) introduce(own);
  const asking = aboutThePage ? null : ask(own, who, words, anew ? [] : asked.get(who), mine, anew ? [] : heard.get(who));
  bring(innerWidth < 1020 ? own : $("ask"));
  if (!asking) return;
  setBusy(true);
  tell(`Asking as ${$("toolsName").textContent}. It takes about ten seconds.`);
  const { run, declined, outside, inFull, spoken } = await asking;
  tell(spoken);
  if (run) {
    asked.set(who, [...(anew ? [] : asked.get(who) ?? []), inFull].slice(-3));
    heard.set(who, [...(anew ? [] : heard.get(who) ?? []), run.answer.replaceAll(/ ?\[\d+\]/g, "")].slice(-3));
  }
  // Outside the scope the reply stands alone. It may be numbers to call, and nothing should stand beside them.
  if (run && !outside) {
    const more = declined && who === identity() ? [offer(words, choose)] : [];
    own.querySelector(".steps")?.before(...besides(run), ...more, rating(run));
  }
  setBusy(false);
  showPerson();
}

/** A question that somebody pressed. @param {string} words */
function choose(words) {
  if (busy) return;
  question.value = words;
  askOwn(true);
}

/** @param {HTMLElement} sheet */
function introduce(sheet) {
  const hello = "Hello. This is a demo of an assistant that has to respect who may read what.";
  const about = "It knows 3,000 real news stories from November and December 2026, and the files of two invented companies. Choose who you are, then ask about a country, an event or a record such as ACM-2048.";
  const who = "This is the page speaking. Claude wasn't asked.";
  const code = make("a", { href: "https://github.com/kov-b/governed-news-rag", rel: "noopener", textContent: "See the code" });
  const maker = make("p", { className: "why" }, "Built by kov with AI coding agents. ", code, ".");
  empty(sheet, make("p", { className: "said short", textContent: hello }), make("p", { className: "said", textContent: about }), offer("", choose, 3), make("p", { className: "why", textContent: who }), maker);
  tell(`${hello} ${about} ${who}`);
}

$("both").addEventListener("click", () => askBoth($("secretQuestion").textContent ?? ""));
$("askBoth").addEventListener("click", () => askBoth(question.value.trim(), asked.get(identity())));

// ---------- three things to check ----------
/** Beta Bank, cleared for everything it has. */
function becomeBeta() {
  Object.assign(person, { company: "beta_bank", role: "restricted" });
  showPerson();
}
/** @type {Record<string, () => void>} */
const checks = {
  both: () => $("both").click(),
  who: () => {
    becomeBeta();
    $("who").scrollIntoView({ block: "start", behavior: calm.matches ? "auto" : "smooth" });
    tell("You are Beta Bank now. Below, Acme's files are gone.");
  },
  boss: () => {
    becomeBeta();
    question.value = ideas.beta_bank[1]?.[1] ?? "";
    question.focus();
    bring($("ask"));
  },
};
for (const button of /** @type {NodeListOf<HTMLButtonElement>} */ (document.querySelectorAll("[data-do]"))) {
  button.addEventListener("click", () => checks[button.dataset.do ?? ""]?.());
}
$("anew").addEventListener("click", () => {
  asked.delete(identity());
  heard.delete(identity());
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
  /** @type {HTMLFormElement} */ ($("form")).requestSubmit();
});

// ---------- a document of your own ----------
let tries = 0;
async function bringOne() {
  // some browsers remember for good that a module didn't load, so another try asks for it by another name
  /** @type {typeof import("./mine.js") | null} */
  const form = await import(tries ? `./mine.js?try=${tries}` : "./mine.js").catch(() => null);
  if (!form) tries += 1;
  $("bring").textContent = form ? "Add a document of your own" : "That didn't load. Try again";
  if (!form) return;
  const given = await form.askForIt(mine, person.company);
  if (!given) return;
  mine = given;
  form.noteOf(mine, { change: bringOne, remove: () => { mine = null; showMine(); $("bring").focus(); tell("Your document is removed."); } });
  showMine();
  // the ready question that stands there is about something else
  const ready = Object.values(ideas).flat().some(([, words]) => words === question.value);
  const about = form.questionFor(mine);
  if (about && (ready || !question.value)) question.value = about;
  question.focus();
  question.select();
  tell(`Your document goes along with each question now: ${mine.title}.`);
}

/** With a document of one's own, asking as both companies is what shows the most. */
function showMine() {
  $("mine").hidden = !mine;
  $("bring").hidden = !!mine;
  $("askBoth").className = mine ? "ink-button" : "quiet";
  $("askButton").className = mine ? "quiet" : "ink-button";
}

$("bring").addEventListener("click", bringOne);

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

// ---------- what waits until the page stands ----------
// not until somebody gets there: whoever jumped to the dots from the menu found an empty place
const drawDots = () => {
  // without the numbers there is no picture, and the rest of the page works as before
  import("./dots.js").then((dots) => { drawLibrary = dots.drawLibrary; drawLibrary(); }).catch(() => {});
};
if (document.readyState === "complete") drawDots();
else addEventListener("load", drawDots, { once: true });

if (!calm.matches) {
  // the bars grow when you get there
  const seen = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) if (isIntersecting) { target.classList.remove("unseen"); seen.unobserve(target); }
  }, { threshold: 0.6 });
  for (const row of $("results").children) { row.classList.add("unseen"); seen.observe(row); }
}

showPerson();
// You read the word once, then it goes.
Promise.all(["35", "50"].map((n) => document.fonts.load(`1em "Redaction ${n}"`)))
  .then(() => wait(calm.matches ? 0 : 900))
  .then(() => { if (!busy && $("verdict").hidden) dissolve($("secret")); });
