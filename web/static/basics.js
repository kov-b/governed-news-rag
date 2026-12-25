// Small helpers that every other part uses.

/** @param {string} id */
export const $ = (id) => /** @type {HTMLElement} */ (document.getElementById(id));

/**
 * A new element. Text is only ever set as text, never as HTML.
 * @template {keyof HTMLElementTagNameMap} T
 * @param {T} tag
 * @param {Partial<HTMLElementTagNameMap[T]>} [props]
 * @param {(Node | string)[]} children
 */
export function make(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

export const calm = matchMedia("(prefers-reduced-motion: reduce)");

/** @param {number} ms */
export const wait = (ms) => new Promise((done) => setTimeout(done, ms));

/**
 * Record numbers, dates and the name of a helpline stay in one piece: "ACM-2066" mustn't break after the hyphen.
 * @param {string} text
 */
export const inOnePiece = (text) =>
  text.split(/(\b[A-Z]{3}-\d{4}\b|\b\d{4}-\d{2}-\d{2}\b|\bTele-MANAS\b)/).map((part, i) => (i % 2 ? make("span", { className: "whole", textContent: part }) : part));

/**
 * Go through copies of a text, one after the other. A later call for the same text wins.
 * @param {HTMLElement} node
 * @param {string[]} stages
 * @param {number} pause
 */
async function copies(node, stages, pause) {
  const turn = Symbol();
  latest.set(node, turn);
  for (const stage of calm.matches ? stages.slice(-1) : stages) {
    if (latest.get(node) !== turn) return;
    if (stage) node.dataset.copy = stage;
    else delete node.dataset.copy;
    await wait(pause);
  }
}
/** @type {WeakMap<HTMLElement, symbol>} */
const latest = new WeakMap();

/**
 * Text comes up like a print in the darkroom: from the copy of a copy to the original.
 * @param {HTMLElement} node
 */
export const develop = (node, stages = ["70", "50", "35", ""]) => copies(node, stages, 130);

/**
 * It must stay readable: the copy of a copy of a copy looked as if a font had failed to load.
 * @param {HTMLElement} node
 */
export const dissolve = (node) => node.dataset.copy !== "35" && copies(node, ["50", "35"], 160);
