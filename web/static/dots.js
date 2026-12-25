// Every dot is a document. Loaded when somebody gets near the picture.

import { $, calm } from "./basics.js";
import { companies, hasCompany, identity, person } from "./people.js";
import { library } from "./server.js";

/** Three fields of dots, and whose documents are in each. */
const fields = [
  { dots: "acmeDots", count: "acmeCount", ink: "--acme", groups: ["acme_corp:public", "acme_corp:analyst", "acme_corp:restricted"] },
  { dots: "newsDots", count: "newsCount", ink: "--toner", groups: ["global_public:public"] },
  { dots: "betaDots", count: "betaCount", ink: "--beta", groups: ["beta_bank:public", "beta_bank:analyst", "beta_bank:restricted"] },
];
const somebody = { public: "Anyone", analyst: "An analyst", restricted: "Someone cleared" };

/** For each person how many documents of each group they can read, as counted by the database. */
const readable = await library();
/** @type {Record<string, number>} */
const all = {};
for (const counts of Object.values(readable)) for (const [group, n] of Object.entries(counts)) all[group] = Math.max(all[group] ?? 0, n);

/** @param {number} n */
const number = (n) => n.toLocaleString("en-US");
/** @param {Record<string, number>} counts @param {string[]} groups */
const sum = (counts, groups) => groups.reduce((n, group) => n + (counts[group] ?? 0), 0);

/** Show what the chosen person can read. */
export function drawLibrary() {
  const mine = readable[identity()] ?? {};
  for (const { dots, count, ink, groups } of fields) {
    const [can, of] = [sum(mine, groups), sum(all, groups)];
    $(count).textContent = can === of ? `all ${number(of)}` : can ? `${number(can)} of ${number(of)}` : `none of ${number(of)}`;
    paint(dots, ink, groups.flatMap((group) => Array(all[group] ?? 0).fill(mine[group] ? 1 : 0)));
  }
  const [can, of] = [sum(mine, Object.keys(all)), sum(all, Object.keys(all))];
  const name = hasCompany() ? `${somebody[person.role]} at ${companies[person.company]}` : "Someone without a company";
  $("count").textContent = `${name} can read ${number(can)} of ${number(of)} documents. ${of > can ? `The other ${number(of - can)} don't exist for them.` : ""}`;
}

/** What each dot looks like now, from 0 (a trace) to 1 (readable). @type {Record<string, number[]>} */
const tones = {};
/** The painting that counts. A new one ends the one before. @type {Record<string, symbol>} */
const latest = {};

/**
 * @param {string} id
 * @param {string} ink
 * @param {number[]} target
 */
function paint(id, ink, target) {
  const canvas = /** @type {HTMLCanvasElement} */ ($(id));
  const pen = canvas.getContext("2d");
  const width = canvas.clientWidth;
  if (!width || !pen) return;
  // as many columns as fit, and the same height for all three on a wide screen
  const wide = innerWidth >= 720;
  const columns = id === "newsDots" ? Math.max(40, Math.round(width / (wide ? 8.1 : 6.2))) : wide ? 8 : 9;
  const cell = width / columns;
  const rows = Math.ceil(target.length / columns);
  const height = Math.ceil(rows * cell);
  const scale = Math.min(devicePixelRatio || 1, 2);
  canvas.style.height = `${height}px`;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);

  const before = tones[id];
  const from = before?.length === target.length ? before : target.map(() => (calm.matches ? 1 : 0));
  const current = (tones[id] = [...from]);
  const style = getComputedStyle(document.documentElement);
  const colour = style.getPropertyValue(ink).trim();
  const trace = style.getPropertyValue("--soft").trim();
  const began = performance.now();
  const turn = (latest[id] = Symbol());
  /** @param {number} time */
  const frame = (time) => {
    if (latest[id] !== turn) return;
    pen.setTransform(scale, 0, 0, scale, 0, 0);
    pen.clearRect(0, 0, width, height);
    let moving = false;
    target.forEach((goal, i) => {
      const column = i % columns, row = Math.floor(i / columns);
      // the change runs across the field like the light in a copier
      const late = (column / columns) * 420 + (row / rows) * 90;
      const share = calm.matches ? 1 : Math.min(1, Math.max(0, (time - began - late) / 260));
      if (share < 1) moving = true;
      const start = from[i] ?? 0;
      const tone = (current[i] = start + (goal - start) * share);
      pen.globalAlpha = 0.4 + 0.6 * tone;
      pen.fillStyle = tone > 0.5 ? colour : trace;
      pen.beginPath();
      pen.arc((column + 0.5) * cell, (row + 0.5) * cell, cell * (0.1 + 0.29 * tone), 0, Math.PI * 2);
      pen.fill();
    });
    if (moving) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

/** @type {ReturnType<typeof setTimeout> | undefined} */
let later;
addEventListener("resize", () => {
  clearTimeout(later);
  later = setTimeout(drawLibrary, 150);
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawLibrary);
