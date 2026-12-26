// A document of the visitor's own: the form for it, and the note that says it goes along. Loaded when somebody asks for it.

/** @import { Company, OwnDocument, Role } from "../types" */

import { $, make } from "./basics.js";
import { about, example } from "./example.js";
import { companies, inks } from "./people.js";

/** @type {Record<Role, string>} */
const readers = { public: "Everybody", analyst: "Analysts", restricted: "Cleared only" };
/** @type {Record<Role, string>} */
const mayRead = { public: "Everybody there may read it.", analyst: "Analysts and cleared people may read it.", restricted: "Only cleared people may read it." };
const [shortest, longest] = [20, 3000];
const promise =
  "If the person asking may read it, it is sent to Anthropic with your question. It isn't stored. Even so, please use no real secrets or personal data.";

/** @type {{ company: OwnDocument["company"], role: Role }} */
const belongs = { company: "acme_corp", role: "restricted" };
const title = Object.assign(document.createElement("input"), { id: "mineTitle", type: "text", required: true, maxLength: 80, autocomplete: "off" });
const text = Object.assign(document.createElement("textarea"), { id: "mineText", required: true, rows: 7 });
const count = make("p", { className: "note", id: "mineCount" });
const add = make("button", { className: "ink-button", type: "submit", textContent: "Add it" });
const cancel = make("button", { className: "quiet", type: "button", textContent: "Cancel" });
const ready = make("button", { className: "textual", type: "button", textContent: "Put in an example" });
text.setAttribute("aria-describedby", count.id);

/**
 * A row of buttons of which one is pressed, as everywhere on the page.
 * @template {string} T
 * @param {string} legend
 * @param {[T, string][]} choices
 * @param {(value: T) => void} choose
 */
function keys(legend, choices, choose) {
  const buttons = choices.map(([value, name]) => {
    const button = make("button", { type: "button", textContent: name, value });
    button.addEventListener("click", () => { choose(value); show(); });
    return button;
  });
  return make("fieldset", {}, make("legend", { textContent: legend }), make("div", { className: "keys" }, ...buttons));
}
const whose = keys("Whose document is it?", [["acme_corp", companies.acme_corp], ["beta_bank", companies.beta_bank]], (company) => { belongs.company = company; });
const who = keys("Who may read it there?", /** @type {[Role, string][]} */ (Object.entries(readers)), (role) => { belongs.role = role; });

const form = make(
  "form",
  {},
  make("header", {}, make("h3", { id: "mineHeading", textContent: "A document of your own" })),
  make("p", {}, "Paste something short and say who may read it. Then ask about it as both companies. ", ready),
  make("div", { className: "field" }, make("label", { htmlFor: title.id, textContent: "Its title" }), title),
  make("div", { className: "field" }, make("label", { htmlFor: text.id, textContent: "Its text" }), text, count),
  make("div", { className: "pair" }, whose, who),
  make("p", { className: "note", id: "minePromise", textContent: promise }),
  make("div", { className: "go" }, add, cancel),
);
const dialog = make("dialog", { className: "sheet mine" }, form);
dialog.setAttribute("aria-labelledby", "mineHeading");
dialog.setAttribute("aria-describedby", "minePromise");
document.body.append(dialog);

/** The colour of the company, what is chosen, and how much room is left. */
function show() {
  dialog.dataset.ink = inks[belongs.company];
  for (const button of /** @type {NodeListOf<HTMLButtonElement>} */ (dialog.querySelectorAll("button[value]"))) {
    button.ariaPressed = String(button.value === belongs.company || button.value === belongs.role);
  }
  const { length } = text.value.trim();
  const over = length - longest;
  const number = (/** @type {number} */ n) => n.toLocaleString("en-US");
  count.textContent = `${number(length)} of ${number(longest)} characters${over > 0 ? `: ${number(over)} too many` : ""}`;
  count.classList.toggle("over", over > 0);
  // said by the browser, at the field, when somebody tries to add it
  text.setCustomValidity(over > 0 ? `Please shorten it by ${number(over)} characters.` : length < shortest ? `Please write at least ${shortest} characters.` : "");
  title.setCustomValidity(title.value.trim() ? "" : "Please give it a title.");
}
for (const field of [title, text]) field.addEventListener("input", show);
ready.addEventListener("click", () => {
  title.value = example.title;
  text.value = example.text;
  show();
  add.focus();
});
cancel.addEventListener("click", () => dialog.close());

/**
 * Open the form. Resolves to the document, or to nothing if somebody thinks better of it.
 * @param {OwnDocument | null} mine the one that goes along so far
 * @param {Company} company the one that is asking, as a first guess at whose it is
 * @returns {Promise<OwnDocument | null>}
 */
export function askForIt(mine, company) {
  if (mine) {
    // what counts, not what somebody typed last time and then didn't want
    title.value = mine.title;
    text.value = mine.text;
    belongs.company = mine.company;
    belongs.role = mine.role;
  } else if (!text.value && company !== "global_public") belongs.company = company;
  show();
  dialog.showModal();
  return new Promise((done) => {
    /** @type {OwnDocument | null} */
    let given = null;
    form.onsubmit = (event) => {
      event.preventDefault();
      // half a letter, cut off while copying, is nothing that can be sent
      given = { title: title.value.trim().toWellFormed(), text: text.value.trim().toWellFormed(), ...belongs };
      dialog.close();
    };
    dialog.onclose = () => done(given);
  });
}

/** What to ask about the example, if it is that. @param {OwnDocument} mine */
export const questionFor = (mine) => (mine.text === example.text ? about : null);

/**
 * The note in the form for questions.
 * @param {OwnDocument} mine
 * @param {{ change: () => void, remove: () => void }} press
 */
export function noteOf(mine, press) {
  const change = make("button", { className: "textual", type: "button", textContent: "Change", ariaLabel: "Change your document" });
  const remove = make("button", { className: "textual", type: "button", textContent: "Remove", ariaLabel: "Remove your document" });
  change.addEventListener("click", press.change);
  remove.addEventListener("click", () => {
    form.reset();
    press.remove();
  });
  const place = $("mine");
  place.dataset.ink = inks[mine.company];
  place.replaceChildren(
    make("p", {}, "With your document: ", make("strong", { textContent: mine.title })),
    make("p", { className: "note", textContent: `It belongs to ${companies[mine.company]}. ${mayRead[mine.role]}` }),
    make("p", { className: "press" }, change, remove),
  );
}
