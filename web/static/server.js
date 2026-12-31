// Talking to the server: signing in, asking, and reading the answer while it comes.

/** @import { OwnDocument, StreamEvent } from "../types" */

import { wait } from "./basics.js";

/** Limits explain themselves. Anything else is not for a visitor to puzzle over. */
export const broken = "Something isn't working on our side right now. It isn't your question. Please try again in a minute.";

/** @param {Response} reply */
const isFull = (reply) => reply.status === 429 || reply.status === 503;

/** @param {Response} reply */
async function problem(reply) {
  if (!isFull(reply)) return new Error(broken);
  const { detail } = await reply.json().catch(() => ({}));
  return new Error(typeof detail === "string" ? detail : "Many people are asking right now. Please try again in a moment.");
}

/**
 * In a rush there is no room for a moment. Google then says "Rate exceeded.", as plain text, and our own queue says in
 * how many seconds to come back. Both pass, so the page waits and asks again, for up to a minute.
 * @param {string} path
 * @param {RequestInit} [options]
 */
async function call(path, options, waiting = () => {}) {
  for (let turn = 1; ; turn++) {
    const reply = await fetch(path, options).catch(() => { throw new Error("The demo can't be reached. Are you online?"); });
    const ours = /json/.test(reply.headers.get("Content-Type") ?? "");
    const soon = Number(reply.headers.get("Retry-After")) <= 10;
    if (turn < 7 && isFull(reply) && (soon || !ours)) {
      waiting();
      await wait(turn * 1000 + Math.random() * 2000);
    } else if (reply.ok) return reply;
    else throw await problem(reply);
  }
}

/**
 * @param {string} path
 * @param {string | null} token
 * @param {unknown} body
 * @param {() => void} [waiting] called when there is no room yet
 */
export const post = (path, token, body, waiting) =>
  call(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) },
    body: JSON.stringify(body),
  }, waiting);

/** @type {Map<string, { token: string, until: number }>} */
const tokens = new Map();

/**
 * @param {string} who
 * @param {() => void} [waiting]
 */
export async function signIn(who, waiting) {
  const known = tokens.get(who);
  if (known && known.until > Date.now()) return known.token;
  const reply = await post("/demo/token", null, { identity: who }, waiting);
  /** @type {string} */
  const token = (await reply.json()).access_token;
  tokens.set(who, { token, until: Date.now() + 10 * 60_000 });
  return token;
}

/**
 * Ask as one person. What comes back are the steps of the agent, and at the end the checked answer.
 * @param {string} who
 * @param {string} question
 * @param {string[]} earlier what the same person asked before
 * @param {string[]} replies what this person was told each time, for "and what got stolen?"
 * @param {OwnDocument | null} mine a document of the visitor's own
 * @param {() => void} waiting
 */
export async function* askAs(who, question, earlier, replies, mine, waiting) {
  const token = await signIn(who, waiting);
  const reply = await post("/stream", token, { question, ...(earlier.length && { earlier_questions: earlier }), ...(replies.length && { earlier_replies: replies.map((text) => text.slice(0, 4000)) }), ...(mine && { own_document: mine }) }, waiting);
  if (reply.body) yield* events(reply.body);
}

/**
 * @param {ReadableStream<Uint8Array>} body
 * @returns {AsyncGenerator<StreamEvent>}
 */
async function* events(body) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    const frames = (rest + decoder.decode(value, { stream: true })).split("\n\n");
    rest = frames.pop() ?? "";
    for (const frame of frames) if (frame.startsWith("data: ")) yield JSON.parse(frame.slice(6));
  }
}

/** How many documents each person can read. @returns {Promise<Record<string, Record<string, number>>>} */
export const library = async () => (await call("/demo/library")).json();
