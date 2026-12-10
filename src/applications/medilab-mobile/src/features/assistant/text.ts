import type { AssistantRecord } from "../../api";
import type { Locale } from "../../i18n";

// What the app takes out of a reply's text before showing it, in case the model writes it despite its rules: a record's
// id in brackets, such as "(ID 369)" or "(task 272)", and a date written as the system stores it.
const BRACKETED_ID = /\s*\(\s*(?:id|task|record)\s*(?:id)?\s*[:#]?\s*\d+\s*\)/gi;
const STORED_DATE = /\b(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?(?![\d:])/g;
// A name shorter than this is not turned into a chip, as it could be any word.
const SHORTEST_NAME = 4;

/** A date, or a date and time, as the person reads it in their language, without seconds. The times the model is given
 * are in the person's time zone already, so the time is shown as written. */
export function readableDate(text: string, language: Locale): string {
  return text.replace(STORED_DATE, (written, year, month, day, hour, minute) => {
    const moment = new Date(Number(year), Number(month) - 1, Number(day), Number(hour ?? 0), Number(minute ?? 0));
    if (Number.isNaN(moment.getTime())) {
      return written;
    }
    const date: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" };
    return moment.toLocaleString(language, hour === undefined ? date : { ...date, hour: "2-digit", minute: "2-digit" });
  });
}

/** The time of a date and time written as the system stores it, as the person reads it; empty when it has none. */
export function readableTime(text: string, language: Locale): string {
  const [, , , , hour, minute] = new RegExp(STORED_DATE.source).exec(text) ?? [];
  if (hour === undefined) {
    return "";
  }
  return new Date(2000, 0, 1, Number(hour), Number(minute)).toLocaleTimeString(language, {
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** A reply's text as the person reads it. */
export function plainText(text: string, language: Locale): string {
  return readableDate(text.replace(BRACKETED_ID, ""), language);
}

/** A run of a line: words, words in bold, or a record named by its code or name. */
export type Run = { text: string; bold?: boolean; code?: boolean } | { record: AssistantRecord; text: string };

/** A line of a reply: a heading, an item of a list with its mark, or a paragraph's line. */
export interface Line {
  kind: "heading" | "item" | "text" | "gap";
  mark?: string;
  runs: Run[];
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// The words that name the records: each one's code, and its name when it is not too short, the longest first.
function namingPattern(records: AssistantRecord[]): { pattern: RegExp; byTerm: Map<string, AssistantRecord> } | null {
  const byTerm = new Map<string, AssistantRecord>();
  records.forEach((record) => record.code && byTerm.set(record.code.toLowerCase(), record));
  records.forEach((record) => {
    const name = record.name.toLowerCase();
    if (name.length >= SHORTEST_NAME && !byTerm.has(name)) {
      byTerm.set(name, record);
    }
  });
  if (!byTerm.size) {
    return null;
  }
  const terms = [...byTerm.keys()].sort((a, b) => b.length - a.length).map(escapeRegExp);
  return { pattern: new RegExp(`(${terms.join("|")})`, "gi"), byTerm };
}

// Whether a character is a letter, of any language, or a digit, so a code inside a longer word is not a chip.
function isWordCharacter(character: string | undefined): boolean {
  return character !== undefined && (character.toLowerCase() !== character.toUpperCase() || /\d/.test(character));
}

function withRecords(text: string, bold: boolean, naming: ReturnType<typeof namingPattern>): Run[] {
  if (!naming) {
    return [{ text, bold }];
  }
  const runs: Run[] = [];
  let from = 0;
  for (const match of text.matchAll(naming.pattern)) {
    const record = naming.byTerm.get(match[0].toLowerCase());
    const end = (match.index ?? 0) + match[0].length;
    if (!record || match.index === undefined || isWordCharacter(text[match.index - 1]) || isWordCharacter(text[end])) {
      continue;
    }
    if (match.index > from) {
      runs.push({ text: text.slice(from, match.index), bold });
    }
    runs.push({ record, text: match[0] });
    from = match.index + match[0].length;
  }
  if (from < text.length) {
    runs.push({ text: text.slice(from), bold });
  }
  return runs;
}

// The runs of a line's text: **bold**, `code`, which is never a chip, and the records the text names as chips.
function runsOf(text: string, naming: ReturnType<typeof namingPattern>): Run[] {
  const runs: Run[] = [];
  for (const piece of text.split(/(\*\*[^*]+\*\*|`[^`]+`)/)) {
    if (!piece) {
      continue;
    }
    if (piece.startsWith("**") && piece.endsWith("**") && piece.length > 4) {
      runs.push(...withRecords(piece.slice(2, -2), true, naming));
    } else if (piece.startsWith("`") && piece.endsWith("`") && piece.length > 2) {
      runs.push({ text: piece.slice(1, -1), code: true });
    } else {
      runs.push(...withRecords(piece.replace(/(^|\s)[*_](\S[^*_]*\S|\S)[*_](?=\s|$|[.,;:!?])/g, "$1$2"), false, naming));
    }
  }
  return runs;
}

/** A reply's text in lines, as the app shows its Markdown: headings, items of a list, paragraphs and the gaps between
 * them, with the records the conversation's answers gave as chips wherever the text names them. */
export function linesOf(text: string, records: AssistantRecord[], language: Locale): Line[] {
  const naming = namingPattern(records);
  const lines: Line[] = [];
  let inCode = false;
  for (const raw of plainText(text, language).split("\n")) {
    if (raw.trim().startsWith("```")) {
      inCode = !inCode;
      continue;
    }
    if (inCode) {
      lines.push({ kind: "text", runs: [{ text: raw, code: true }] });
      continue;
    }
    const line = raw.trim();
    if (!line) {
      if (lines.length && lines.at(-1)?.kind !== "gap") {
        lines.push({ kind: "gap", runs: [] });
      }
      continue;
    }
    const heading = /^#{1,6}\s+(.*)$/.exec(line);
    const bullet = /^[-*•]\s+(.*)$/.exec(line);
    const numbered = /^(\d+[.)])\s+(.*)$/.exec(line);
    if (heading) {
      lines.push({ kind: "heading", runs: runsOf(heading[1], naming) });
    } else if (bullet) {
      lines.push({ kind: "item", mark: "•", runs: runsOf(bullet[1], naming) });
    } else if (numbered) {
      lines.push({ kind: "item", mark: numbered[1], runs: runsOf(numbered[2], naming) });
    } else {
      lines.push({ kind: "text", runs: runsOf(line, naming) });
    }
  }
  while (lines.at(-1)?.kind === "gap") {
    lines.pop();
  }
  return lines;
}
