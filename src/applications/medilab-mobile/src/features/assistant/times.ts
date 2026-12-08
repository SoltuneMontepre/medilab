import type { Locale } from "../../i18n";

const pad = (value: number) => String(value).padStart(2, "0");

/** A moment as MediLab stores it: in UTC, as `YYYY-MM-DD HH:MM:SS`. */
export function serverTime(moment: Date): string {
  return (
    `${moment.getUTCFullYear()}-${pad(moment.getUTCMonth() + 1)}-${pad(moment.getUTCDate())} ` +
    `${pad(moment.getUTCHours())}:${pad(moment.getUTCMinutes())}:${pad(moment.getUTCSeconds())}`
  );
}

/** A moment MediLab stored in UTC. */
export function fromServer(at: string): Date {
  return new Date(`${at.replace(" ", "T")}Z`);
}

/** When something happened, as the web shows it: its time today, else its day and time. */
export function timeOf(at: string, language: Locale, now = new Date()): string {
  if (!at) {
    return "";
  }
  const moment = fromServer(at);
  if (Number.isNaN(moment.getTime())) {
    return "";
  }
  if (moment.toDateString() === now.toDateString()) {
    return moment.toLocaleTimeString(language, { hour: "2-digit", minute: "2-digit" });
  }
  return moment.toLocaleString(language, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

/** The quick picks of a date the assistant asks for: today, tomorrow and next Monday. */
export function datePicks(now = new Date()): { key: "today" | "tomorrow" | "nextMonday"; day: Date }[] {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const tomorrow = new Date(today);
  tomorrow.setDate(today.getDate() + 1);
  // The Monday of the week after this one, as luxon's `plus({ weeks: 1 }).startOf("week")` on the web.
  const nextMonday = new Date(today);
  nextMonday.setDate(today.getDate() + 7 - ((today.getDay() + 6) % 7));
  return [
    { key: "today", day: today },
    { key: "tomorrow", day: tomorrow },
    { key: "nextMonday", day: nextMonday },
  ];
}
