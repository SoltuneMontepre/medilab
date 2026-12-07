import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime } from "@web/core/l10n/dates";

const { DateTime } = luxon;

// The periods a person picks in one click; weeks start on Monday.
export function periodPresets(today = DateTime.local().startOf("day")) {
  const range = (from, to) => ({ from: from.toISODate(), to: to.toISODate() });
  const previous = (unit) => today.minus({ [`${unit}s`]: 1 });
  return [
    { key: "today", label: _t("Today"), ...range(today, today) },
    { key: "yesterday", label: _t("Yesterday"), ...range(today.minus({ days: 1 }), today.minus({ days: 1 })) },
    { key: "this_week", label: _t("This week"), ...range(today.startOf("week"), today.endOf("week")) },
    { key: "last_week", label: _t("Last week"), ...range(previous("week").startOf("week"), previous("week").endOf("week")) },
    { key: "this_month", label: _t("This month"), ...range(today.startOf("month"), today.endOf("month")) },
    {
      key: "last_month",
      label: _t("Last month"),
      ...range(previous("month").startOf("month"), previous("month").endOf("month")),
    },
    { key: "this_quarter", label: _t("This quarter"), ...range(today.startOf("quarter"), today.endOf("quarter")) },
    {
      key: "last_quarter",
      label: _t("Last quarter"),
      ...range(previous("quarter").startOf("quarter"), previous("quarter").endOf("quarter")),
    },
    { key: "this_year", label: _t("This year"), ...range(today.startOf("year"), today.endOf("year")) },
    { key: "last_year", label: _t("Last year"), ...range(previous("year").startOf("year"), previous("year").endOf("year")) },
  ];
}

export function periodLabel(from, to) {
  const format = (iso) => DateTime.fromISO(iso).toLocaleString(DateTime.DATE_MED);
  return from === to ? format(from) : `${format(from)} – ${format(to)}`;
}

// Days for a period of up to a month, weeks up to four months, months beyond.
export function defaultInterval(from, to) {
  const days = DateTime.fromISO(to).diff(DateTime.fromISO(from), "days").days + 1;
  if (days <= 31) {
    return "day";
  }
  return days <= 120 ? "week" : "month";
}

const BUCKET_LABELS = {
  day: (start) => start.toLocaleString({ day: "numeric", month: "short" }),
  week: (start) => _t("W%(week)s", { week: start.weekNumber }),
  month: (start) => start.toLocaleString({ month: "short", year: "2-digit" }),
};
const BUCKET_TITLES = {
  day: (start) => start.toLocaleString(DateTime.DATE_MED_WITH_WEEKDAY),
  week: (start, end) =>
    _t("Week %(week)s: %(from)s – %(to)s", {
      week: start.weekNumber,
      from: start.toLocaleString({ day: "numeric", month: "short" }),
      to: end.minus({ days: 1 }).toLocaleString({ day: "numeric", month: "short" }),
    }),
  month: (start) => start.toLocaleString({ month: "long", year: "numeric" }),
};

// The days, weeks or months of the period, the first and last cut to it.
export function buckets(from, to, interval) {
  const first = DateTime.fromISO(from).startOf("day");
  const last = DateTime.fromISO(to).plus({ days: 1 }).startOf("day");
  const result = [];
  let start = first;
  while (start < last) {
    const end = DateTime.min(start.startOf(interval).plus({ [`${interval}s`]: 1 }), last);
    result.push({
      start,
      end,
      label: BUCKET_LABELS[interval](start),
      title: BUCKET_TITLES[interval](start, end),
    });
    start = end;
  }
  return result;
}

// The tests with their dates as luxon dates, parsed once.
export function withDates(tests) {
  const parse = (value) => (value ? deserializeDateTime(value) : null);
  return tests.map((test) => ({
    ...test,
    received: parse(test.received_at),
    due: parse(test.due_date),
    approved: parse(test.approved_at),
    cancelled: parse(test.cancelled_at),
    reached: parse(test.reached_at),
  }));
}

const within = (moment, start, end) => Boolean(moment) && moment >= start && moment < end;

// Whether a test had reached its department and was neither approved nor cancelled at the moment.
export function openAt(test, moment) {
  return Boolean(test.reached) && test.reached < moment && !(test.approved && test.approved < moment) && !(test.cancelled && test.cancelled < moment);
}

const average = (values) => (values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null);

// The figures of each day, week or month: tests received and completed in it, and in progress and overdue at its end,
// or now while it lasts.
export function bucketMeasures(tests, periodBuckets, now) {
  return periodBuckets.map((bucket) => {
    const moment = DateTime.min(bucket.end, DateTime.max(now, bucket.start));
    const received = tests.filter((test) => test.is_received && within(test.received, bucket.start, bucket.end));
    const completed = tests.filter((test) => test.is_completed && within(test.approved, bucket.start, bucket.end));
    const open = bucket.start > now ? [] : tests.filter((test) => openAt(test, moment));
    const overdue = open.filter((test) => test.due && test.due < moment);
    const timed = completed.filter((test) => test.tat_days !== null);
    const targeted = completed.filter((test) => test.target_days !== null);
    return {
      ...bucket,
      future: bucket.start > now,
      received,
      completed,
      open,
      overdue,
      tat: average(timed.map((test) => test.tat_days)),
      target: average(targeted.map((test) => test.target_days)),
      onTime: completed.length ? (100 * completed.filter((test) => test.on_time).length) / completed.length : null,
    };
  });
}

// The figures of a set of tests, as the cards count them.
export function summarize(tests) {
  const completed = tests.filter((test) => test.is_completed);
  const open = tests.filter((test) => test.is_open);
  const timed = completed.filter((test) => test.tat_days !== null);
  return {
    received: tests.filter((test) => test.is_received).length,
    completed: completed.length,
    in_progress: open.length,
    overdue: tests.filter((test) => test.is_overdue).length,
    tat_days: average(timed.map((test) => test.tat_days)),
    on_time: completed.length ? (100 * completed.filter((test) => test.on_time).length) / completed.length : null,
    completion: completed.length + open.length ? (100 * completed.length) / (completed.length + open.length) : null,
  };
}

// The figures each department's tests add up to, busiest first.
// Every department given keeps its row, so an empty period shows zeros instead of a shorter table.
export function departmentMeasures(tests, departments = []) {
  const groups = new Map(departments.map((department) => [department.id, { id: department.id, name: department.name, tests: [] }]));
  for (const test of tests) {
    const key = test.department_id || 0;
    if (!groups.has(key)) {
      groups.set(key, { id: key, name: test.department || _t("No department"), tests: [] });
    }
    groups.get(key).tests.push(test);
  }
  return [...groups.values()]
    .map((group) => ({ ...group, ...summarize(group.tests) }))
    .sort((a, b) => b.received + b.in_progress - (a.received + a.in_progress) || a.name.localeCompare(b.name));
}

// The tests as a CSV file, with a byte order mark so Excel reads Vietnamese.
export function toCsv(columns, rows) {
  const cell = (value) => {
    const text = value === null || value === undefined ? "" : String(value);
    return /[",\n;]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const lines = [columns.map((column) => cell(column.label)).join(",")];
  for (const row of rows) {
    lines.push(columns.map((column) => cell(column.csv(row))).join(","));
  }
  return "﻿" + lines.join("\r\n");
}
