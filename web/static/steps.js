// What the agent is doing, in words for a visitor: a line for each step while it happens, folded away afterwards.

import { $, make } from "./basics.js";

/** Each step by its name on the server: while it happens, and when it is done. @type {Record<string, [string, string?]>} */
const steps = {
  input_guard: ["Reading the question", "Read the question"],
  ask_in_full: ["Looking at your earlier questions", "Looked at your earlier questions"],
  parse_intent: ["Working out what is asked", "Worked out what is asked"],
  compare_limits: ["Comparing every limit you may read", "Compared every limit you may read, without Claude"],
  plan_tools: ["Choosing its searches", "Chose its searches, before reading anything"],
  call_mcp_tools: ["Searching the database"],
  name_the_biggest: ["Comparing how many news sites carried each story", "Compared how many news sites carried each story, without Claude"],
  rerank_and_compact: ["Sorting what it found", "Put the best ones first"],
  injection_sensor: ["Looking for orders hidden in the text", "Looked for orders hidden in the text"],
  generate_cited_answer: ["Claude is reading them", "Claude read them and replied"],
  search_freely: ["Claude is searching and reading", "Claude searched, read and wrote"],
  verify_citations: ["Checking every source", "Compared every source with what was found"],
};

/**
 * The list of steps on one sheet.
 * @param {HTMLElement} sheet
 */
export function startLog(sheet) {
  const list = make("ol", { className: "log" });
  sheet.append(list);
  const start = performance.now();
  /** When each step was over. @type {Record<string, number>} */
  const over = { start };
  const seconds = () => ((performance.now() - start) / 1000).toFixed(1);
  /** @param {string} text */
  const line = (text) => {
    const item = make("li", {}, make("time", { textContent: seconds() }), make("span", { textContent: text }));
    list.append(item);
    return item;
  };
  /** @type {HTMLElement | null} */
  let now = null;
  /** The step that is happening. Nothing: it is over. @param {string} [text] */
  const doing = (text) => {
    now?.remove();
    now = text ? line(text) : null;
    now?.lastElementChild?.classList.add("now");
  };
  return {
    over,
    doing,
    /** @param {string} text */
    done(text) {
      doing();
      line(text);
    },
    /** @param {string} name */
    started(name) {
      if (steps[name]) doing(steps[name][0]);
    },
    /** @param {string} name */
    finished(name) {
      if (!steps[name]) return;
      over[name] = performance.now();
      doing();
      if (steps[name][1]) line(steps[name][1]);
    },
    /** The best passages, while Claude still reads. Whether the answer rests on them isn't known yet. @param {string[]} titles */
    found(titles) {
      const names = titles.map((title) => make("li", { textContent: title }));
      line("Not checked yet, but these look best:").lastElementChild?.append(make("ul", { className: "found" }, ...names));
    },
    drop: () => list.replaceChildren(),
    /** Once there is an answer, the steps fold away below it. */
    fold() {
      doing();
      const count = list.children.length;
      if (count) sheet.append(make("details", { className: "steps" }, make("summary", { textContent: `${count} ${count === 1 ? "step" : "steps"} in ${seconds()} seconds` }), list));
      else list.remove();
    },
  };
}

/**
 * The four boxes further down show what the last question really took.
 * @param {Record<string, number>} over
 */
export function showTimes({ start, plan_tools, rerank_and_compact, injection_sensor = rerank_and_compact, search_freely, generate_cited_answer = search_freely, verify_citations }) {
  const parts = {
    plan: [start, plan_tools],
    search: [plan_tools, rerank_and_compact],
    claude: [injection_sensor, generate_cited_answer],
    check: [generate_cited_answer, verify_citations],
  };
  for (const [part, [from = NaN, to = NaN]] of Object.entries(parts)) {
    const ms = to - from;
    const text = Number.isNaN(ms) ? "" : ms < 100 ? "under 0.1 s for your last question" : `${(ms / 1000).toFixed(1)} s for your last question`;
    $(`took-${part}`).textContent = text;
  }
}
