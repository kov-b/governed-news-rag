// One person's sheet: asks for them, and draws what comes back. Answers are only ever set as text, never as HTML.

/** @import { Citation, OwnDocument, Run } from "../types" */

import { calm, develop, inOnePiece, make } from "./basics.js";
import { askAs, broken } from "./server.js";
import { showTimes, startLog } from "./steps.js";

/**
 * Ask as one person and show it on one sheet. Resolves to what came back and `spoken`, the same for a screen reader.
 * @param {HTMLElement} sheet
 * @param {string} who
 * @param {string} question
 * @param {string[]} [earlier]
 * @param {OwnDocument | null} [mine]
 * @param {string[]} [replies] only ever this person's own: another company's would tell what it may read
 */
export async function ask(sheet, who, question, earlier = [], mine = null, replies = []) {
  sheet.style.minHeight = `${sheet.offsetHeight}px`; // the page mustn't jump while an answer is on its way
  sheet.ariaBusy = "true";
  empty(sheet);
  document.fonts.load('1em "Redaction 70"').catch(() => {}); // the first letters of an answer, needed only now
  const log = startLog(sheet);
  try {
    const run = await listen(log, who, question, earlier, mine, replies);
    showTimes(log.over);
    const { flags } = run.summary;
    const inFull = flags.asked_in_full || question;
    if (inFull !== question) sheet.append(make("p", { className: "why" }, "Understood as: ", make("q", { textContent: inFull })));
    // a question outside the scope gets its reply as it is: it may be numbers to call for somebody in need
    const declined = run.summary.abstained;
    const outside = flags.abstain_reason_type === "out_of_scope";
    const spoken = declined && !outside ? drawRefusal(sheet, run) : drawAnswer(sheet, run);
    if (outside) log.drop(); // nothing was searched, and beside numbers to call it would only be in the way
    return { run, declined, outside, inFull, spoken };
  } catch (error) {
    const spoken = error instanceof Error ? error.message : broken;
    sheet.append(make("p", { className: "said", textContent: spoken }));
    return { run: null, declined: false, outside: false, inFull: question, spoken };
  } finally {
    log.fold();
    sheet.ariaBusy = null;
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
 * @param {OwnDocument | null} mine
 * @param {string[]} replies
 * @returns {Promise<Run>}
 */
async function listen(log, who, question, earlier, mine, replies) {
  /** @type {Run} */
  const run = { who, question, mine, run_id: "", thread_id: "", answer: "", citations: [], summary: { abstained: false, abstain_reason: "", flags: {} } };
  log.doing("Signing in");
  for await (const event of askAs(who, question, earlier, replies, mine, () => log.doing("Many people are asking right now. Waiting for a place"))) {
    if (event.type === "RUN_STARTED") {
      run.run_id = event.runId;
      run.thread_id = event.threadId;
    }
    else if (event.type === "STEP_STARTED") log.started(event.stepName);
    else if (event.type === "STEP_FINISHED") log.finished(event.stepName);
    else if (event.type === "TOOL_CALL_RESULT") {
      const { tool, returned_count: n } = JSON.parse(event.content);
      const s = n === 1 ? "" : "s";
      log.done(tool === "hybrid_search" ? `Got ${n} passage${s} this person may read` : `Counted ${n} event${s}`);
    } else if (event.type === "TEXT_MESSAGE_CONTENT") run.answer += event.delta;
    else if (event.type === "CUSTOM" && event.name === "found") log.found(event.value);
    else if (event.type === "CUSTOM" && event.name === "citations") run.citations = event.value;
    else if (event.type === "CUSTOM" && event.name === "run_summary") run.summary = event.value;
    else if (event.type === "RUN_ERROR") throw new Error(broken);
  }
  // a fault of ours must never look like "there is no evidence"
  if (run.summary.abstained && ["tool_error", "budget"].includes(run.summary.flags.abstain_reason_type ?? "")) throw new Error(ours(run.answer) ? broken : run.answer);
  return run;
}

const FIGURE = /(?<![\w.,-])\d[\d,.]*\d? (?:tonnes|hours|days|weeks|months|percent|containers|USD|US dollars)\b/g;

/**
 * "970 tonnes", when one company file gives the answer and it is about one figure: that is what somebody asked for, and
 * it stood in the middle of a long sentence.
 * @param {string} found
 * @param {Citation[]} citations
 */
function theFigure(found, citations) {
  const figures = new Set(found.match(FIGURE));
  const [figure = ""] = figures;
  return figures.size === 1 && citations.length === 1 && citations[0]?.source_type === "tenant_doc" ? figure : "";
}

/** @param {HTMLElement} sheet @param {Run} run */
function drawAnswer(sheet, { answer, citations }) {
  // What the question asks for and nothing was found on stands apart, after an empty line.
  const [found = "", ...missing] = answer.trim().split("\n\n");
  const said = dated(found, sheet) ?? make("p", { className: found.length < 190 ? "said short" : "said" }, ...withMarks(found, sheet));
  // read out once, with the sentence
  const figure = theFigure(found, citations);
  if (figure) sheet.append(make("p", { className: "figure", textContent: figure, ariaHidden: "true" }));
  sheet.append(said);
  if (missing.length) sheet.append(make("p", { className: "why" }, ...inOnePiece(missing.join(" "))));
  if (citations.length) sheet.append(make("ol", { className: "sources" }, ...citations.map(source)));
  develop(said);
  const sources = citations.length ? ` ${citations.length} ${citations.length === 1 ? "source" : "sources"}.` : "";
  return answer.replaceAll(/ ?\[\d+\]/g, "").replaceAll(/^- (\d{4}-\d{2}-\d{2}):/gm, (_, date) => `${day(date)}:`) + sources;
}

/**
 * News comes as lines such as "- 2026-12-09: EU grants ... [2]". Here each day stands once, above what happened on it.
 * @param {string} text
 * @param {HTMLElement} sheet
 */
function dated(text, sheet) {
  const lines = text.split("\n").map((line) => /^- (\d{4}-\d{2}-\d{2}): (.+)$/.exec(line));
  const list = make("dl", { className: "said days" });
  let before = "";
  for (const [, date = "", what = ""] of lines.map((line) => line ?? [])) {
    if (!what) return null;
    if (date !== before) list.append(make("dt", {}, make("time", { dateTime: date, textContent: day(date) })));
    list.append(make("dd", {}, ...withMarks(what, sheet)));
    before = date;
  }
  return list;
}

/** The first sentence of every refusal in English. Without it the reply is in the language of the question. */
const DECLINE = "I can't answer this from the documents and events you have access to.";

/** @param {string} answer whether it is in English, or not there at all */
const ours = (answer) => !answer.trim() || answer.startsWith(DECLINE);

/** @param {HTMLElement} sheet @param {Run} run */
function drawRefusal(sheet, { answer, summary }) {
  if (!ours(answer)) {
    const theirs = make("p", { className: "said short" }, ...inOnePiece(answer.trim()));
    sheet.append(theirs);
    develop(theirs);
    return answer.trim();
  }
  const kind = summary.flags.abstain_reason_type;
  const verdict = kind === "no_evidence" ? "Nothing found." : "Not enough evidence.";
  const said = make("p", { className: "said short", textContent: verdict });
  sheet.append(said);
  // The first sentence is always the same. After it comes the reason: in Claude's words, or in the app's own when
  // Claude wasn't even asked.
  const reason = answer.replace(DECLINE, "").trim() || "Nothing this person may read answers the question.";
  if (kind === "llm_declined") sheet.append(make("blockquote", {}, ...inOnePiece(reason)), make("p", { className: "why", textContent: "Claude, about what it was given" }));
  else sheet.append(make("p", { className: "why" }, ...inOnePiece(reason)));
  develop(said);
  return `${verdict} ${reason}`;
}

/**
 * "... 970 tonnes [1]": the number in brackets becomes a button that points at its source. It stays with the word before
 * it, so that it never stands alone on a line.
 * @param {string} text
 * @param {HTMLElement} sheet
 */
export function withMarks(text, sheet) {
  // the word may hold no brackets: in "woman. [1][2][3]" it was read as "[2]", and only the first and the last became buttons
  return text.split(/([^\s[\]]{0,24} ?\[\d+\])/).flatMap((part) => {
    const [, word = "", n = ""] = /^(.*)\[(\d+)\]$/.exec(part) ?? [];
    if (!n) return inOnePiece(part);
    const mark = make("button", { type: "button", className: "cite", textContent: n, ariaLabel: `Source ${n}` });
    mark.addEventListener("click", () => {
      for (const item of sheet.querySelectorAll(".sources li")) {
        const lit = item.firstElementChild?.textContent === n;
        item.classList.toggle("lit", lit);
        if (lit) item.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
      }
    });
    return make("span", { className: "whole" }, word, mark);
  });
}

/** @param {string} iso */
const day = (iso) => new Date(`${iso.slice(0, 10)}T12:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

/** @param {Citation} c */
function source(c) {
  const counted = c.source_type === "gdelt_metrics";
  const yours = c.source_type === "own_document";
  const news = !counted && !yours && c.source_type !== "tenant_doc";
  const title = counted ? "A count of news events" : c.title || "Untitled";
  const href = c.source_uri ?? "";
  const name = news && /^https?:\/\//.test(href) ? make("a", { href, target: "_blank", rel: "noopener noreferrer nofollow", textContent: title }) : make("span", { textContent: title });
  const kind = counted ? "added up by the database" : news ? "news event" : yours ? `added by you, ${c.access_role}` : `company file, ${c.access_role || "internal"}`;
  return make("li", {}, make("b", { textContent: String(c.index) }), make("div", {}, name, make("small", {}, kind, ...(c.event_date ? [", ", make("span", { className: "whole", textContent: day(c.event_date) })] : []))));
}
