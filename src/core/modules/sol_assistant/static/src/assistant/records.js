import { markup } from "@odoo/owl";

import { escape } from "./markdown";

// A record as the panel shows it: a chip with its type's icon, its code or name and its status, which opens the record
// in the main screen. The cards and the replies' texts show the same chip.

export function recordKey(record) {
  return `${record.model}:${record.id}`;
}

// The meanings a status is drawn in, as the screens draw them; a status the server gave no meaning is grey.
const TONES = new Set(["warning", "info", "success", "danger", "muted"]);

function tone(record) {
  return TONES.has(record.status_tone) ? record.status_tone : "muted";
}

// A status as a small chip in the colour of its meaning.
export function statusHtml(label, meaning) {
  return `<span class="o_assistant_status o_assistant_status_${meaning}">${escape(label)}</span>`;
}

// The chip's HTML; a click on it is given to openRecord by the element that shows it.
export function chipHtml(record) {
  const title = [record.type, record.code && record.name !== record.code ? record.name : "", record.status]
    .filter(Boolean)
    .join(" · ");
  const status = record.status
    ? `<span class="o_assistant_chip_status o_assistant_status_${tone(record)}">${escape(record.status)}</span>`
    : "";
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

// The statuses the records gave, by their label as the person reads it, each with its meaning.
function statusTerms(records) {
  const statuses = new Map();
  for (const record of records) {
    if (record.status && !statuses.has(record.status)) {
      statuses.set(record.status, tone(record));
    }
  }
  return statuses;
}

// The words as whole words, the longest first.
function wordPattern(words, flags) {
  const sorted = [...words].sort((a, b) => b.length - a.length).map(escapeRegExp);
  return new RegExp(`(?<![\\p{L}\\p{N}_-])(${sorted.join("|")})(?![\\p{L}\\p{N}_])`, flags);
}

// The text nodes a word of which may become a chip: those outside a link, a code block and a status chip.
function freeTexts(root) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (!node.parentElement.closest("a, pre, code, .o_assistant_status") && !SKIPPED.has(node.parentElement.tagName)) {
      texts.push(node);
    }
  }
  return texts;
}

// Each word the pattern finds in the free text nodes, replaced by the HTML drawn for it.
function replaceWords(root, pattern, draw) {
  for (const node of freeTexts(root)) {
    // Split by the pattern's group, the odd pieces are the words found.
    const pieces = node.textContent.split(pattern);
    if (pieces.length === 1) {
      continue;
    }
    const holder = document.createElement("template");
    holder.innerHTML = pieces.map((piece, index) => (index % 2 ? draw(piece) : escape(piece))).join("");
    node.replaceWith(holder.content);
  }
}

// The HTML of a reply's text with the codes and names of the records the answers gave turned into chips, and the
// statuses the records gave, written as the person reads them, turned into status chips in the colour of their meaning.
// Words in a link or a code block stay as they are; inline code that is only a code becomes its chip. A record's chip
// leaves its status off when its line, such as an item of a list, shows that status as a chip.
export function withChips(html, records, statusRecords = records) {
  const terms = namingTerms(records);
  const statuses = statusTerms(statusRecords);
  if (!terms.size && !statuses.size) {
    return html;
  }
  const root = document.createElement("div");
  root.innerHTML = html;
  if (terms.size) {
    for (const code of [...root.querySelectorAll("code")]) {
      const record = !code.closest("pre") && terms.get(code.textContent.trim().toLowerCase());
      if (record) {
        code.outerHTML = chipHtml(record);
      }
    }
    replaceWords(root, wordPattern(terms.keys(), "giu"), (word) => chipHtml(terms.get(word.toLowerCase())));
  }
  if (statuses.size) {
    // A status is found only as the records write it, so the same word in a sentence, such as "done", stays a word.
    replaceWords(root, wordPattern(statuses.keys(), "gu"), (label) => statusHtml(label, statuses.get(label)));
  }
  for (const chip of [...root.querySelectorAll(".o_assistant_chip")]) {
    dropRepeatedStatus(chip);
    keepWithNextWord(chip);
  }
  return root.innerHTML;
}

// A record's status left off its chip when the chip's line shows the same status as a chip of its own.
function dropRepeatedStatus(chip) {
  const status = chip.querySelector(".o_assistant_chip_status");
  const line = chip.parentElement.closest("li, p, h6, td") || chip.parentElement;
  const repeated = [...line.querySelectorAll(".o_assistant_status")].some(
    (found) => !found.closest(".o_assistant_chip") && found.textContent === status?.textContent,
  );
  if (status && repeated) {
    status.remove();
  }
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
