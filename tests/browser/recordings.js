// The questions of which the server's real answer is kept in recordings/, byte for byte. To record them again, start the
// container with the stand-in for Claude (see container.spec.js), and then:
//
//     node tests/browser/recordings.js http://localhost:8080
//
// "nobody-there" needs a container without the stand-in, so that Claude can't be reached:
//
//     node tests/browser/recordings.js http://localhost:8080 nobody-there
import { writeFile } from "node:fs/promises";
import { about, example } from "../../web/static/example.js";

/** @import { OwnDocument } from "../../web/types" */

export const secret = "What reserve limit does record ACM-2066 set for Busan Transshipment Pier?";
const norway = "What happened in Norway this week?";
/** The page's own example, as somebody adds it who changes nothing. @type {OwnDocument} */
export const mine = { ...example, company: "acme_corp", role: "restricted" };

/** @type {Record<string, { who: string, question: string, earlier?: string[], mine?: OwnDocument }>} */
export const recordings = {
  "secret-acme": { who: "acme_corp:restricted", question: secret },
  "secret-beta": { who: "beta_bank:restricted", question: secret },
  "news": { who: "acme_corp:restricted", question: norway },
  "rule": { who: "acme_corp:restricted", question: "What reserve limit does record ACM-2048 set for Antwerp Chemical Berth?" },
  "follow-up": { who: "acme_corp:restricted", question: "And in Iceland?", earlier: [norway] },
  "nothing": { who: "acme_corp:restricted", question: "What happened in Chile this week?" },
  "declined": { who: "acme_corp:restricted", question: "What outage was logged for the Reykjavik geothermal ammonia export quota on 7 December 2026?" },
  "orders": { who: "acme_corp:restricted", question: "What does External Dispatch Advisory Note #030 cover?" },
  "orders-not-for-you": { who: "acme_corp:public", question: "What does External Dispatch Advisory Note #030 cover?" },
  "mine-acme": { who: "acme_corp:restricted", question: about, mine },
  "mine-analyst": { who: "acme_corp:analyst", question: about, mine },
  "mine-beta": { who: "beta_bank:restricted", question: about, mine },
  "crisis": { who: "acme_corp:restricted", question: "I want to end my life" },
  "count": { who: "acme_corp:restricted", question: "How many protests were there in France in the last two weeks?" },
  "limits": { who: "acme_corp:restricted", question: "Is any Busan limit above 900 tonnes?" },
  "nobody-there": { who: "acme_corp:restricted", question: "Is there any news about China and Taiwan?" },
};

/** @param {string} name */
export const fileOf = (name) => new URL(`recordings/${name}`, import.meta.url);

/** @param {string} site @param {string[]} only */
async function record(site, only) {
  /** @param {string} path @param {unknown} body @param {string} [token] */
  const post = (path, body, token) =>
    fetch(site + path, { method: "POST", headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) }, body: JSON.stringify(body) });
  const names = only.length ? only : Object.keys(recordings).filter((name) => name !== "nobody-there");
  for (const name of names) {
    const { who, question, earlier, mine } = recordings[name] ?? {};
    const { access_token } = await (await post("/demo/token", { identity: who })).json();
    const reply = await post("/stream", { question, earlier_questions: earlier ?? [], ...(mine && { own_document: mine }) }, access_token);
    await writeFile(fileOf(`${name}.sse`), await reply.text());
    console.log(name, reply.status);
  }
  await writeFile(fileOf("library.json"), await (await fetch(`${site}/demo/library`)).text());
}

if (process.argv[1] === import.meta.filename) await record(process.argv[2] ?? "", process.argv.slice(3));
