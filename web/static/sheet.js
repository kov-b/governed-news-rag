// One person's sheet: asks for them, and draws what comes back. Answers are only ever set as text, never as HTML.

/** @import { Citation, Run } from "../types" */

import { calm, develop, inOnePiece, make } from "./basics.js";
import { askAs, broken, post, signIn } from "./server.js";
import { showTimes, startLog } from "./steps.js";

/**
 * Ask as one person and show it on one sheet. Resolves to what a reader would take away.
 * @param {HTMLElement} sheet
 * @param {string} who
 * @param {string} question
 * @param {string[]} [earlier]
 */
export async function ask(sheet, who, question, earlier = []) {
  sheet.style.minHeight = `${sheet.offsetHeight}px`; // the page mustn't jump while an answer is on its way
  empty(sheet);
  const log = startLog(sheet);
  try {
    const run = await listen(log, who, question, earlier);
    showTimes(log.over);
    const { flags } = run.summary;
    const inFull = flags.asked_in_full || question;
    if (inFull !== question) sheet.append(make("p", { className: "why" }, "Understood as: ", make("q", { textContent: inFull })));
    // a question outside the scope gets its reply as it is: it may be numbers to call for somebody in need
    const declined = run.summary.abstained;
    if (declined && flags.abstain_reason_type !== "out_of_scope") drawRefusal(sheet, run);
    else drawAnswer(sheet, run);
    sheet.append(rating(run));
    return { declined, answer: run.answer, citations: run.citations, inFull, failed: false };
  } catch (error) {
    sheet.append(make("p", { className: "said", textContent: error instanceof Error ? error.message : broken }));
    return { declined: false, answer: "", citations: [], inFull: question, failed: true };
  } finally {
    log.fold();
    sheet.style.minHeight = "";
  }
}

/** Only the name at the top stays. @param {HTMLElement} sheet @param {Node[]} instead */
export const empty = (sheet, ...instead) => sheet.replaceChildren(...sheet.querySelectorAll(":scope > header"), ...instead);

/**
 * Follow one question to its end, with a line in the log for each step.
 * @param {ReturnType<typeof startLog>} log
 * @param {string} who
 * @param {string} question
 * @param {string[]} earlier
 * @returns {Promise<Run>}
 */
async function listen(log, who, question, earlier) {
  /** @type {Run} */
  const run = { who, question, run_id: "", thread_id: "", answer: "", citations: [], summary: { abstained: false, abstain_reason: "", flags: {} } };
  log.doing("Signing in");
  for await (const event of askAs(who, question, earlier, () => log.doing("Many people are asking right now. Waiting for a place"))) {
    if (event.type === "RUN_STARTED") {
      run.run_id = event.runId;
      run.thread_id = event.threadId;
    }
    else if (event.type === "STEP_STARTED") log.started(event.stepName);
    else if (event.type === "STEP_FINISHED") log.finished(event.stepName);
    else if (event.type === "TOOL_CALL_RESULT") {
      const { tool, returned_count: n } = JSON.parse(event.content);
      log.done(tool === "hybrid_search" ? `Got ${n} passages this person may read` : `Counted ${n} events`);
    } else if (event.type === "TEXT_MESSAGE_CONTENT") run.answer += event.delta;
    else if (event.type === "CUSTOM" && event.name === "citations") run.citations = event.value;
    else if (event.type === "CUSTOM" && event.name === "run_summary") run.summary = event.value;
    else if (event.type === "RUN_ERROR") throw new Error(broken);
  }
  // a fault of ours must never look like "there is no evidence"
  if (run.summary.abstained && ["tool_error", "budget"].includes(run.summary.flags.abstain_reason_type ?? "")) throw new Error(broken);
  return run;
}

/** @param {HTMLElement} sheet @param {Run} run */
function drawAnswer(sheet, { answer, citations }) {
  // What the question asks for and nothing was found on stands apart, after an empty line.
  const [found = "", ...missing] = answer.trim().split("\n\n");
  const said = make("p", { className: found.length < 190 ? "said short" : "said" }, ...withMarks(found, sheet));
  sheet.append(said);
  if (missing.length) sheet.append(make("p", { className: "why" }, ...inOnePiece(missing.join(" "))));
  if (citations.length) sheet.append(make("ol", { className: "sources" }, ...citations.map(source)));
  develop(said);
}

/** @param {HTMLElement} sheet @param {Run} run */
function drawRefusal(sheet, { answer, summary }) {
  const kind = summary.flags.abstain_reason_type;
  const said = make("p", { className: "said short", textContent: kind === "no_evidence" ? "Nothing found." : "Not enough evidence." });
  sheet.append(said);
  // The first sentence is always the same. After it comes the reason: in Claude's words, or in the app's own when
  // Claude wasn't even asked.
  const reason = answer.replace(/^I can't answer this from the documents and events you have access to\.\s*/, "").trim();
  if (reason && kind === "llm_declined") sheet.append(make("blockquote", {}, ...inOnePiece(reason)), make("p", { className: "why", textContent: "Claude, about what it was given" }));
  else sheet.append(make("p", { className: "why" }, ...inOnePiece(reason || "Nothing this person may read answers the question.")));
  develop(said);
}

/**
 * "... 970 tonnes [1]": the number in brackets becomes a button that points at its source.
 * @param {string} text
 * @param {HTMLElement} sheet
 */
function withMarks(text, sheet) {
  return text.split(/(\[\d+\])/).flatMap((part) => {
    const n = /^\[(\d+)\]$/.exec(part)?.[1];
    if (!n) return inOnePiece(part);
    const mark = make("button", { type: "button", className: "cite", textContent: n, ariaLabel: `Source ${n}` });
    mark.addEventListener("click", () => {
      for (const item of sheet.querySelectorAll(".sources li")) {
        const lit = item.firstElementChild?.textContent === n;
        item.classList.toggle("lit", lit);
        if (lit) item.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
      }
    });
    return mark;
  });
}

/** @param {string | null} [iso] */
const day = (iso) => (iso ? new Date(`${iso.slice(0, 10)}T12:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) : "");

/** @param {Citation} c */
function source(c) {
  const counted = c.source_type === "gdelt_metrics";
  const news = !counted && c.source_type !== "tenant_doc";
  const title = counted ? "A count of news events" : c.title || "Untitled";
  const href = c.source_uri ?? "";
  const name = news && /^https?:\/\//.test(href) ? make("a", { href, target: "_blank", rel: "noopener noreferrer nofollow", textContent: title }) : make("span", { textContent: title });
  const kind = counted ? "added up by the database" : news ? "news event" : `company file, ${c.access_role || "internal"}`;
  return make("li", {}, make("b", { textContent: String(c.index) }), make("div", {}, name, make("small", { textContent: [kind, day(c.event_date)].filter(Boolean).join(", ") })));
}

/** Only on your own computer. The public demo keeps nothing, so it doesn't ask. @param {Run} run */
function rating({ who, question, run_id, thread_id, answer }) {
  const box = make("div", { className: "rate" }, make("span", { textContent: "Was this right?" }));
  for (const [text, rating] of [["Yes", "up"], ["No", "down"]]) {
    const button = make("button", { type: "button", textContent: text });
    button.addEventListener("click", async () => {
      const body = { question, run_id, thread_id, answer_excerpt: answer.slice(0, 500), rating, reason_category: rating === "up" ? "accurate" : "other" };
      const saved = await signIn(who).then((token) => post("/feedback", token, body)).then(() => "Thank you, saved.", () => "Couldn't save that.");
      box.replaceChildren(make("span", { textContent: saved }));
    });
    box.append(button);
  }
  return box;
}
