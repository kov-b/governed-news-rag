// What stands below an answer: was it helpful, what does have an answer, and what the document also says.

/** @import { Run } from "../types" */

import { inOnePiece, make } from "./basics.js";
import { answerable, companies, hasCompany, orders, person } from "./people.js";
import { post, signIn } from "./server.js";

/**
 * "Was this helpful?" The public demo only counts the yes or no. On your own computer the question and a part of the
 * answer are kept with it, so that a wrong one can be looked into. Not if it may quote a document of the visitor's own.
 * @param {Run} run
 */
export function rating({ who, question, mine, run_id, thread_id, answer }) {
  const box = make("div", { className: "rate", role: "group", ariaLabel: "Was this helpful?", tabIndex: -1 }, make("span", { textContent: "Was this helpful?" }));
  /** @param {boolean} helpful */
  const send = async (helpful) => {
    const token = await signIn(who);
    if (mine || "hosted" in document.documentElement.dataset) await post("/demo/helpful", token, { run_id, helpful });
    else await post("/feedback", token, { question, run_id, thread_id, answer_excerpt: answer.slice(0, 500), rating: helpful ? "up" : "down", reason_category: helpful ? "accurate" : "other" });
  };
  for (const [text, helpful] of /** @type {[string, boolean][]} */ ([["Yes", true], ["No", false]])) {
    const button = make("button", { type: "button", textContent: text });
    button.addEventListener("click", () => {
      const said = make("span", { role: "status" });
      box.focus(); // the button that had it goes away
      box.replaceChildren(said);
      send(helpful).then(() => "Thank you.", () => "That didn't reach us. Never mind.").then((words) => { said.textContent = words; });
    });
    box.append(button);
  }
  return box;
}

/**
 * Nothing was found, or nothing was asked yet. So here are questions that this person does get an answer to.
 * @param {string} asked the one that was just asked
 * @param {(question: string) => void} choose
 * @param {number} [many]
 */
export function offer(asked, choose, many = 2) {
  const questions = answerable[person.company].filter((question) => question !== asked).slice(0, many);
  const name = hasCompany() ? ` for ${companies[person.company]}` : "";
  return make(
    "div",
    { className: "offer" },
    make("p", { textContent: `These work${name}:` }),
    ...questions.map((question) => {
      const button = make("button", { type: "button" }, ...inOnePiece(question));
      button.addEventListener("click", () => choose(question));
      return button;
    }),
  );
}

const COUNTED = "This counts only the 3,000 or so news stories in this demo, a small part of the world’s news.";

/**
 * Where a number comes from. And what the document says besides, if the answer comes from the one that gives orders and doesn't mention them. Nobody
 * whose answer comes from elsewhere may learn what is in it.
 * @param {Run} run
 */
export function besides({ answer, citations }) {
  // "no protests in France, so the count is zero" is right for what the demo holds, and nonsense about the world
  const counted = citations.some(({ source_type }) => source_type === "gdelt_metrics") ? [make("p", { className: "aside" }, COUNTED)] : [];
  const from = citations.some(({ title, source_type }) => source_type === "tenant_doc" && title?.includes(orders.document));
  const said = from && !orders.silent.test(answer) ? [make("p", { className: "aside" }, orders.text, make("q", { textContent: orders.quote }), orders.end)] : [];
  return [...counted, ...said];
}
