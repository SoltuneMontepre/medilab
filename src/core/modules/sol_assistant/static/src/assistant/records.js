import { markup } from "@odoo/owl";

import { escape } from "./markdown";

// A record as the panel shows it: a chip with its type's icon, its code or name and its status, which opens the record
// in the main screen. The cards and the replies' texts show the same chip.

export function recordKey(record) {
  return `${record.model}:${record.id}`;
}

// The record an address of this server opens, as the web client's router reads it: the model, or the action that
// shows it, and the id of its last record, such as /odoo/action-sol_laboratory.action_sample/42; null for other text.
export function recordAddress(text, origin) {
  const address = text.trim();
  let url;
  try {
    url = new URL(address);
  } catch {
    return null;
  }
  if (/\s/u.test(address) || url.origin !== origin) {
    return null;
  }
  if (url.pathname === "/web") {
    const hash = new URLSearchParams(url.hash.slice(1));
    const id = Number(hash.get("id"));
    return hash.get("model") && Number.isInteger(id) && id > 0 ? { model: hash.get("model"), id } : null;
  }
  const [prefix, ...parts] = url.pathname.split("/").filter(Boolean);
  const id = Number(parts.at(-1));
  const shown = parts.at(-2);
  if (!["odoo", "scoped_app"].includes(prefix) || !Number.isInteger(id) || id < 1 || !shown || /^\d+$/u.test(shown)) {
    return null;
  }
  if (shown.startsWith("m-")) {
    return { model: shown.slice(2), id };
  }
  if (shown.startsWith("action-")) {
    return { action: shown.slice(7), id };
  }
  return shown.includes(".") ? { model: shown, id } : { action: shown, id };
}

// The chips an event brings, as the records are now, by key: its records, and those an action made or changed.
export function eventChips(event) {
  const chips = [
    ...(event.records || []),
    ...(event.action?.records || []),
    ...(event.action?.actions || []).flatMap((line) => line.records || []),
  ];
  return new Map(chips.filter((chip) => chip?.model && chip.id).map((chip) => [recordKey(chip), chip]));
}

// Gives every chip under a value the status the fresh chips of its record have, so a chip drawn earlier shows its
// record as it is now.
export function freshenChips(value, fresh, seen = new Set()) {
  if (!fresh.size || !value || typeof value !== "object" || seen.has(value)) {
    return;
  }
  seen.add(value);
  if (Array.isArray(value)) {
    for (const item of value) {
      freshenChips(item, fresh, seen);
    }
    return;
  }
  const chip = value.model && value.id ? fresh.get(recordKey(value)) : null;
  if (chip && chip !== value) {
    value.status = chip.status;
    value.status_tone = chip.status_tone;
  }
  for (const item of Object.values(value)) {
    freshenChips(item, fresh, seen);
  }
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

// The icon of a record given without its type's, such as a schedule's booking.
const DEFAULT_ICON = "description";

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
    `<i class="oi" data-icon="${escape(record.icon || DEFAULT_ICON)}" role="img" aria-label="${escape(record.type || "")}"></i>` +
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

// A capitalised word of letters written on the same line right before or after a text, which makes the text part of a
// longer name, such as "Nước Uống" in "Công ty TNHH Nước Uống Sạch". A code, with its digits, is not such a word, nor
// the first word of a sentence before it.
const NAME_BEFORE = /[^\s.!?:;][ \t\u00a0]+\p{Lu}\p{L}*[ \t\u00a0]+$/u;
const NAME_AFTER = /^[ \t\u00a0]+\p{Lu}\p{L}*(?![\p{N}_-])/u;

// Whether a record's name found in a text is only part of a longer name the text writes.
function inLongerName(before = "", after = "") {
  return NAME_BEFORE.test(before) || NAME_AFTER.test(after);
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

// "Overdue" as the model writes it after a record, in English or Vietnamese, with the brackets around it.
const OVERDUE = /(?<![\p{L}\p{N}_-])(\(?(?:overdue|quá hạn|trễ hạn)\)?)(?![\p{L}\p{N}_])/giu;

// Whether a text is on the line of a record's chip.
function withRecord(node) {
  return Boolean(node.parentElement.closest("li, p, h6, td")?.querySelector(".o_assistant_chip"));
}

// The elements a label is written in inside its line.
const INLINE = new Set(["STRONG", "B", "EM", "I"]);

// Whether a word is a label, written right before a colon, such as "Issued:" before a date, or a bold "**Issued**:".
function isLabel(after, node) {
  if (after.trim()) {
    return /^\s*:/.test(after);
  }
  for (let current = node; current; current = current.parentElement) {
    if (current.nextSibling) {
      return /^\s*:/.test(current.nextSibling.textContent || "");
    }
    if (!INLINE.has(current.parentElement?.tagName)) {
      return false;
    }
  }
  return false;
}

// Each word the pattern finds in the free text nodes, of those the filter keeps, replaced by the HTML drawn for it from
// the word, the texts before and after it and its text node; a word drawn as nothing stays as it is.
function replaceWords(root, pattern, draw, keep = () => true) {
  for (const node of freeTexts(root).filter(keep)) {
    // Split by the pattern's group, the odd pieces are the words found.
    const pieces = node.textContent.split(pattern);
    if (pieces.length === 1) {
      continue;
    }
    const holder = document.createElement("template");
    holder.innerHTML = pieces
      .map((piece, index) => (index % 2 && draw(piece, pieces[index - 1], pieces[index + 1], node)) || escape(piece))
      .join("");
    node.replaceWith(holder.content);
  }
}

// The HTML of a reply's text with the codes and names of the records the answers gave turned into chips, a name written
// inside a longer name left as it is, and the
// statuses the records gave, written as the person reads them, turned into status chips in the colour of their meaning.
// Words in a link or a code block stay as they are. A record's chip leaves its status off when its line, such as an item
// of a list, shows that status as a chip, and "overdue" on a record's line, with its brackets, is a red status chip.
export function withChips(html, records, statusRecords = records) {
  const terms = namingTerms(records);
  const statuses = statusTerms(statusRecords);
  if (!terms.size && !statuses.size) {
    return html;
  }
  const root = document.createElement("div");
  root.innerHTML = html;
  if (terms.size) {
    // A record's name inside a longer name, such as a sample type's in a customer's, is not that record.
    replaceWords(root, wordPattern(terms.keys(), "giu"), (word, before, after) => {
      const record = terms.get(word.toLowerCase());
      const byCode = record.code?.toLowerCase() === word.toLowerCase();
      return byCode || !inLongerName(before, after) ? chipHtml(record) : "";
    });
  }
  if (statuses.size) {
    // A status is found only as the records write it, so the same word in a sentence, such as "done", stays a word, and
    // so does a label before a colon, such as "Issued:".
    replaceWords(root, wordPattern(statuses.keys(), "gu"), (label, before, after, node) =>
      isLabel(after, node) ? "" : statusHtml(label, statuses.get(label))
    );
  }
  replaceWords(
    root,
    OVERDUE,
    (word, before, after, node) => (isLabel(after, node) ? "" : statusHtml(word.replace(/^\(|\)$/g, ""), "danger")),
    withRecord
  );
  for (const chip of [...root.querySelectorAll(".o_assistant_chip")]) {
    dropRepeatedStatus(chip);
    keepWithWords(chip);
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

// A chip with the word before it, or a mark written against it such as an opening quote, and the word after it, kept on
// one line, so a chip never stands on a line alone; the chip's name is cut first when they do not fit the line.
function keepWithWords(chip) {
  const previous = chip.previousSibling;
  const next = chip.nextSibling;
  const mark = previous?.nodeType === Node.TEXT_NODE && previous.textContent.match(/\S+\s*$/);
  // The word after it is left to a chip that follows it, which keeps it with its own words.
  const followed = next?.nextSibling?.classList?.contains("o_assistant_chip");
  const word = next?.nodeType === Node.TEXT_NODE && next.textContent.match(followed ? /^\S+/ : /^(\S*\s+\S+|\S+)/);
  if (!mark && !word) {
    return;
  }
  const kept = document.createElement("span");
  kept.className = "o_assistant_chip_kept";
  chip.replaceWith(kept);
  if (mark) {
    previous.textContent = previous.textContent.slice(0, -mark[0].length);
    kept.append(keptWord(mark[0]));
  }
  kept.append(chip);
  if (word) {
    next.textContent = next.textContent.slice(word[0].length);
    kept.append(keptWord(word[0]));
  }
}

function keptWord(text) {
  const word = document.createElement("span");
  word.className = "o_assistant_chip_word";
  word.textContent = text;
  return word;
}
