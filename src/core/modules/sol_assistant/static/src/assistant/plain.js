import { session } from "@web/session";

const { DateTime } = luxon;

// What the panel takes out of a reply's text before showing it, in case the model writes it despite its rules: a record's
// id in brackets, such as "(ID 369)" or "(task 272)", an operation's name, and a date written as the system stores it.

const BRACKETED_ID = /\s*\(\s*(?:id|task|record)\s*(?:id)?\s*[:#]?\s*\d+\s*\)/gi;
const STORED_DATE = /\b(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?(?![\d:])/g;

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// Each operation's label by its name and by its name as the model is given it, without dots; an operation without a
// label, which the panel shows otherwise, is left out.
function operationLabels() {
  const labels = new Map();
  for (const [name, label] of Object.entries(session.assistant?.operations || {})) {
    if (label === name) {
      continue;
    }
    labels.set(name.toLowerCase(), label);
    labels.set(name.replaceAll(".", "_").toLowerCase(), label);
  }
  return labels;
}

let namesPattern;
let labels;

function namedOperations() {
  if (namesPattern === undefined) {
    labels = operationLabels();
    const names = [...labels.keys()].sort((a, b) => b.length - a.length).map(escapeRegExp);
    namesPattern = names.length ? new RegExp(`\`?\\b(${names.join("|")})\\b\`?`, "gi") : null;
  }
  return namesPattern;
}

// A date, or a date and time, as the person reads it in their language, without seconds. The times the model is given
// are in the person's time zone already, so the time is shown as written.
export function readableDate(text) {
  return text.replace(STORED_DATE, (written, year, month, day, hour, minute) => {
    const moment = DateTime.fromObject({
      year: Number(year),
      month: Number(month),
      day: Number(day),
      hour: Number(hour || 0),
      minute: Number(minute || 0),
    });
    if (!moment.isValid) {
      return written;
    }
    const date = { day: "numeric", month: "short", year: "numeric" };
    return moment.toLocaleString(hour === undefined ? date : { ...date, hour: "2-digit", minute: "2-digit" });
  });
}

// The time of a date and time written as the system stores it, as the person reads it, or nothing when it has none.
export function readableTime(text) {
  const found = [...text.matchAll(STORED_DATE)][0];
  if (!found || found[4] === undefined) {
    return "";
  }
  return DateTime.fromObject({ hour: Number(found[4]), minute: Number(found[5]) }).toLocaleString(DateTime.TIME_SIMPLE);
}

// A reply's text as the person reads it.
export function plainText(text) {
  let plain = text.replace(BRACKETED_ID, "");
  const pattern = namedOperations();
  if (pattern) {
    plain = plain.replace(pattern, (written, name) => labels.get(name.toLowerCase()) || written);
  }
  return readableDate(plain);
}
