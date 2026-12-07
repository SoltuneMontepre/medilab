import { markup } from "@odoo/owl";

import { escape } from "./markdown";

// A record as the panel shows it: a chip with its type's icon, its code or name and its status, which opens the record
// in the main screen. The cards and the replies' texts show the same chip.

export function recordKey(record) {
  return `${record.model}:${record.id}`;
}

// The chip's HTML; a click on it is given to openRecord by the element that shows it.
export function chipHtml(record) {
  const title = [record.type, record.code && record.name !== record.code ? record.name : "", record.status]
    .filter(Boolean)
    .join(" · ");
  const status = record.status ? `<span class="o_assistant_chip_status">${escape(record.status)}</span>` : "";
  return (
    `<a href="#" class="o_assistant_chip" data-model="${escape(record.model)}" data-id="${record.id}" title="${escape(title)}">` +
    `<i class="oi" data-icon="${escape(record.icon)}" role="img" aria-label="${escape(record.type)}"></i>` +
    `<span class="o_assistant_chip_label">${escape(record.code || record.name)}</span>${status}</a>`
  );
}

export function chipMarkup(record) {
  return markup(chipHtml(record));
}

// Open the record in the main screen; the panel stays open with its conversation.
export function openRecord(actionService, record) {
  return actionService.doAction({
    type: "ir.actions.act_window",
    res_model: record.model,
    res_id: record.id,
    views: [[false, "form"]],
  });
}

// The chip a click landed on, as the record it opens, or nothing.
export function clickedRecord(event) {
  const chip = event.target.closest(".o_assistant_chip");
  return chip ? { model: chip.dataset.model, id: Number(chip.dataset.id) } : null;
}

const SKIPPED = new Set(["A", "PRE"]);
const SHORTEST_NAME = 4;

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// The words that name the records: each one's code, and its name when it is not too short, the code first.
function namingTerms(records) {
  const terms = new Map();
  for (const record of records) {
    if (record.code) {
      terms.set(record.code.toLowerCase(), record);
    }
  }
  for (const record of records) {
    const name = record.name?.trim();
    if (name && name.length >= SHORTEST_NAME && !terms.has(name.toLowerCase())) {
      terms.set(name.toLowerCase(), record);
    }
  }
  return terms;
}

// The HTML of a reply's text with the codes and names of the records the answers gave turned into chips. Words in a
// link or a code block stay as they are; inline code that is only a code becomes its chip.
export function withChips(html, records) {
  const terms = namingTerms(records);
  if (!terms.size) {
    return html;
  }
  const words = [...terms.keys()].sort((a, b) => b.length - a.length).map(escapeRegExp);
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}_-])(${words.join("|")})(?![\\p{L}\\p{N}_])`, "giu");
  const root = document.createElement("div");
  root.innerHTML = html;
  for (const code of [...root.querySelectorAll("code")]) {
    const record = !code.closest("pre") && terms.get(code.textContent.trim().toLowerCase());
    if (record) {
      code.outerHTML = chipHtml(record);
    }
  }
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (!node.parentElement.closest("a, pre, code") && !SKIPPED.has(node.parentElement.tagName)) {
      texts.push(node);
    }
  }
  for (const node of texts) {
    // Split by the pattern's group, the odd pieces are the words that name a record.
    const pieces = node.textContent.split(pattern);
    if (pieces.length === 1) {
      continue;
    }
    const holder = document.createElement("template");
    holder.innerHTML = pieces
      .map((piece, index) => (index % 2 ? chipHtml(terms.get(piece.toLowerCase())) : escape(piece)))
      .join("");
    node.replaceWith(holder.content);
  }
  for (const chip of [...root.querySelectorAll(".o_assistant_chip")]) {
    keepWithNextWord(chip);
  }
  return root.innerHTML;
}

// A chip, a mark written against it such as an opening quote, and the word after it, kept on one line, so a chip never
// ends a line alone.
function keepWithNextWord(chip) {
  const previous = chip.previousSibling;
  const next = chip.nextSibling;
  const mark = previous?.nodeType === Node.TEXT_NODE && previous.textContent.match(/\S+$/);
  const word = next?.nodeType === Node.TEXT_NODE && next.textContent.match(/^(\S*\s+\S+|\S+)/);
  if (!mark && !word) {
    return;
  }
  const kept = document.createElement("span");
  kept.className = "o_assistant_chip_kept";
  chip.replaceWith(kept);
  if (mark) {
    previous.textContent = previous.textContent.slice(0, -mark[0].length);
    kept.append(mark[0]);
  }
  kept.append(chip);
  if (word) {
    next.textContent = next.textContent.slice(word[0].length);
    kept.append(word[0]);
  }
}
