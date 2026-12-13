import { deserializeDateTime } from "@web/core/l10n/dates";

const { DateTime } = luxon;

// When something happened, from its UTC time: its time today, else its day and time.
export function timeOf(at) {
  if (!at) {
    return "";
  }
  const moment = deserializeDateTime(at);
  if (moment.hasSame(DateTime.now(), "day")) {
    return moment.toLocaleString(DateTime.TIME_SIMPLE);
  }
  return moment.toLocaleString({ day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}
