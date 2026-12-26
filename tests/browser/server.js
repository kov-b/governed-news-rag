// Serves the page as the app does, with the same strict policy, and answers with what the real app once answered: the
// recordings. It needs no container, no database and no key, so the tests in the browser take seconds.
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { isDeepStrictEqual } from "node:util";
import { fileOf, recordings } from "./recordings.js";

const web = new URL("../../web/", import.meta.url);
const types = { html: "text/html; charset=utf-8", js: "text/javascript", css: "text/css", svg: "image/svg+xml", png: "image/png", woff2: "font/woff2", txt: "text/plain" };

// read from the app itself, so that a test can't pass under a policy that nobody has online
const source = await readFile(new URL("../../src/gdelt_intel/api/web.py", import.meta.url), "utf8");
const policy = [.../_POLICY = "; "\.join\(\s*\[(.*?)\]/s.exec(source)?.[1]?.matchAll(/"([^"]+)"/g) ?? []].map((rule) => rule[1]).join("; ");
if (!policy.includes("script-src 'self'")) throw new Error("The page's policy wasn't found in api/web.py");

/** @param {string} path */
async function file(path) {
  const type = types[/** @type {keyof typeof types} */ (path.split(".").pop())];
  const body = await readFile(new URL(path, web));
  if (type !== types.html) return { type, body };
  return { type, body: body.toString().replace("<html ", "<html data-hosted data-own-document ").replaceAll("{origin}", "") };
}

/** @param {{ question: string, earlier_questions?: string[], own_document?: unknown }} body @param {string | undefined} badge */
const answerTo = ({ question, earlier_questions: before = [], own_document: mine }, badge) =>
  Object.keys(recordings).find((name) => {
    const it = recordings[name];
    return badge === `Bearer ${it?.who}` && it?.question === question && String(it.earlier ?? []) === String(before) && isDeepStrictEqual(it.mine, mine);
  });

/** Cut where it hurts: in the middle of a frame, and of a letter that takes more than one byte. @param {Buffer} text */
function* pieces(text) {
  for (let i = 0; i < text.length; i += 211) yield text.subarray(i, i + 211);
}

createServer(async (request, reply) => {
  const path = new URL(request.url ?? "/", "http://localhost").pathname;
  /** @param {number} status @param {unknown} body */
  const json = (status, body) => reply.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(body));
  let sent = "";
  for await (const piece of request) sent += piece;
  if (path === "/demo/library") return json(200, JSON.parse(await readFile(fileOf("library.json"), "utf8")));
  if (path === "/demo/token") return json(200, { access_token: JSON.parse(sent).identity });
  if (path === "/demo/helpful") return reply.writeHead(204).end();
  if (path === "/demo/tool-token") return json(200, { access_token: "a-badge-for-the-tools" });
  if (path === "/stream") {
    const name = answerTo(JSON.parse(sent), request.headers.authorization);
    if (!name) return json(500, { detail: `Nothing is recorded for ${request.headers.authorization}: ${sent}` });
    reply.writeHead(200, { "Content-Type": "text/event-stream" });
    for (const piece of pieces(await readFile(fileOf(`${name}.sse`)))) {
      reply.write(piece);
      await new Promise(setImmediate);
    }
    return reply.end();
  }
  const found = await file(path === "/" ? "index.html" : path === "/about" ? "about.html" : path.slice(1)).catch(() => null);
  if (!found) return json(404, { detail: "Not Found" });
  return reply.writeHead(200, { "Content-Type": found.type, "Content-Security-Policy": policy }).end(found.body);
}).listen(Number(process.env.PORT ?? 18080), "127.0.0.1");
