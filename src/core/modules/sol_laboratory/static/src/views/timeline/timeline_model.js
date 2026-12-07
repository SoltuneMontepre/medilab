import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, serializeDateTime } from "@web/core/l10n/dates";
import { Model } from "@web/model/model";
import { assignLanes } from "./timeline_utils";

const { DateTime } = luxon;

// Scale-aware minimum widths so short bookings and deadline points always keep readable titles inside their bars.
const SCALE_SHARES = {
  day: { min: 0.08, point: 0.1 },
  week: { min: 0.115, point: 0.125 },
  month: { min: 0.075, point: 0.085 },
};

export class TimelineModel extends Model {
  setup(params) {
    this.meta = { ...params, focus: DateTime.local(), perspective: null, lastGroupByKey: "" };
    this.data = { rows: [], outsideCount: 0, nearestDate: null };
    this.searchParams = null;
  }

  async load(searchParams) {
    const nextGroupKey = JSON.stringify(searchParams?.groupBy || []);
    if (nextGroupKey !== this.meta.lastGroupByKey) {
      this.meta.perspective = null;
      this.meta.lastGroupByKey = nextGroupKey;
    }
    this.searchParams = searchParams;
    this.data = await this.fetch();
  }

  get range() {
    const start = this.meta.focus.startOf(this.meta.scale);
    return { start, end: start.plus({ [this.meta.scale + "s"]: 1 }) };
  }

  get groupField() {
    const [groupBy] = this.searchParams?.groupBy || [];
    return (
      this.meta.perspective ||
      groupBy?.split(":")[0] ||
      this.searchParams?.context.timeline_row_field ||
      this.meta.rowField
    );
  }

  get hasGroupBy() {
    return Boolean(this.searchParams?.groupBy?.length);
  }

  async setPerspective(field) {
    this.meta.perspective = field;
    await this.reload();
  }

  async setScale(scale) {
    this.meta.scale = scale;
    await this.reload();
  }

  async move(step) {
    this.meta.focus = this.meta.focus.plus({ [this.meta.scale + "s"]: step });
    await this.reload();
  }

  async today() {
    this.meta.focus = DateTime.local();
    await this.reload();
  }

  async jumpToNearest() {
    if (!this.data.nearestDate) {
      return;
    }
    this.meta.focus = this.data.nearestDate;
    await this.reload();
  }

  async reload() {
    this.data = await this.fetch();
    this.notify();
  }

  async fetch() {
    const { dateStart, dateStop, dateDeadline, statusField, subtitleField, resModel, fields } = this.meta;
    const { start, end } = this.range;
    const from = serializeDateTime(start);
    const to = serializeDateTime(end);
    const planned = new Domain([
      [dateStart, "<", to],
      [dateStop, ">", from],
    ]);
    const periods = [planned];
    if (dateDeadline && this.meta.showUnplanned) {
      periods.push(
        new Domain([
          [dateStart, "=", false],
          [dateDeadline, ">=", from],
          [dateDeadline, "<", to],
        ]),
      );
    }
    const inPeriod = Domain.or(periods);
    const domain = Domain.and([this.searchParams.domain, inPeriod]).toList();
    const groupField = this.groupField;
    const { combineField, rowInfo } = this.meta;
    const hasTaskFields = Boolean(fields?.task_code && fields?.display_title);
    const fieldNames = [
      ...new Set([
        "display_name",
        hasTaskFields ? "task_code" : null,
        hasTaskFields ? "display_title" : null,
        fields?.document_ref_code ? "document_ref_code" : null,
        dateStart,
        dateStop,
        dateDeadline,
        statusField,
        subtitleField,
        groupField,
        combineField,
      ]),
    ];

    const anyDatedPeriods = [new Domain([[dateStart, "!=", false]])];
    if (dateDeadline && this.meta.showUnplanned) {
      anyDatedPeriods.push(new Domain([[dateDeadline, "!=", false]]));
    }
    const allDatedDomain = Domain.and([this.searchParams.domain, Domain.or(anyDatedPeriods)]);
    const outsideDomain = Domain.and([allDatedDomain, Domain.not(inPeriod)]).toList();
    const dateOrder = [dateStart ? `${dateStart} desc` : null, dateDeadline ? `${dateDeadline} desc` : null]
      .filter(Boolean)
      .join(", ");

    const [records, rowsInfo, outsideCount, latestOutside] = await Promise.all([
      this.orm.searchRead(resModel, domain, fieldNames.filter(Boolean), {
        context: this.searchParams.context,
      }),
      rowInfo ? this.orm.call(resModel, rowInfo, [groupField], { context: this.searchParams.context }) : [],
      this.orm.searchCount(resModel, outsideDomain, { context: this.searchParams.context }),
      this.orm.searchRead(resModel, outsideDomain, [dateStart, dateDeadline].filter(Boolean), {
        limit: 1,
        order: dateOrder || "id desc",
        context: this.searchParams.context,
      }),
    ]);

    let nearestDate = null;
    if (latestOutside?.length) {
      const sample = latestOutside[0];
      const rawDt = sample[dateStart] || (dateDeadline ? sample[dateDeadline] : null);
      if (rawDt) {
        nearestDate = deserializeDateTime(rawDt);
      }
    }

    // Every row of the perspective shows, idle ones too, unless the search narrows the rows themselves.
    const narrowed = JSON.stringify(this.searchParams.domain).includes(`"${groupField}"`);
    return {
      rows: this.makeRows(records, groupField, narrowed ? [] : rowsInfo),
      outsideCount,
      nearestDate,
    };
  }

  makeRows(records, groupField, rowsInfo = []) {
    const { dateStart, dateStop, dateDeadline, statusField, subtitleField, scale } = this.meta;
    const shares = SCALE_SHARES[scale] || SCALE_SHARES.week;
    const { start: rangeStart, end: rangeEnd } = this.range;
    const rangeStartMs = rangeStart.toMillis();
    const rangeEndMs = rangeEnd.toMillis();
    const span = rangeEndMs - rangeStartMs;
    const minSpan = span * shares.min;
    const pointSpan = span * shares.point;

    const rows = new Map();
    for (const info of rowsInfo) {
      rows.set(info.id, { key: info.id, label: info.label, info, items: [] });
    }
    for (const record of records) {
      const [key, label] = this.groupOf(record[groupField], groupField);
      if (!rows.has(key)) {
        rows.set(key, { key, label, items: [] });
      }
      const deadline = record[dateDeadline] ? deserializeDateTime(record[dateDeadline]) : null;
      const startAt = record[dateStart] ? deserializeDateTime(record[dateStart]) : deadline;
      const isPoint = !record[dateStart] || !record[dateStop];
      let start = Math.max(rangeStartMs, startAt.toMillis());
      let end = isPoint ? start + pointSpan : Math.min(rangeEndMs, deserializeDateTime(record[dateStop]).toMillis());
      const requiredSpan = isPoint ? pointSpan : minSpan;
      if (end - start < requiredSpan) {
        if (start + requiredSpan <= rangeEndMs) {
          end = start + requiredSpan;
        } else {
          end = rangeEndMs;
          start = Math.max(rangeStartMs, end - requiredSpan);
        }
      }
      const rawSubtitle = subtitleField && record[subtitleField] ? this.groupOf(record[subtitleField], subtitleField)[1] : "";
      rows.get(key).items.push({
        id: record.id,
        recordId: record.id,
        code: record.task_code || "",
        name: record.display_title || record.display_name,
        combine: this.meta.combineField ? this.groupOf(record[this.meta.combineField], this.meta.combineField) : null,
        subtitle: rawSubtitle || record.document_ref_code || "",
        status: record[statusField],
        startAt,
        start,
        end,
        deadline,
        isPoint,
      });
    }
    const order = new Map(rowsInfo.map((info, index) => [info.id, index]));
    const sorted = [...rows.values()].sort((a, b) => {
      if (order.has(a.key) || order.has(b.key)) {
        return (order.get(a.key) ?? Infinity) - (order.get(b.key) ?? Infinity);
      }
      if (a.key === false) {
        return 1;
      }
      if (b.key === false) {
        return -1;
      }
      return String(a.label).localeCompare(String(b.label));
    });
    for (const row of sorted) {
      row.totalCount = row.items.length;
      if (this.meta.combineField) {
        row.items = this.combineRuns(row);
      }
      row.lanes = assignLanes(row.items);
    }
    return sorted;
  }

  // Bookings of one row sharing a value of the combine field, a start and an end are one run: they show as one bar
  // with how many they are, against the capacity the row gives for the value.
  combineRuns(row) {
    const runs = new Map();
    for (const item of row.items) {
      const key = item.isPoint ? `item-${item.id}` : `${item.combine?.[0]}|${item.start}|${item.end}`;
      if (!runs.has(key)) {
        runs.set(key, []);
      }
      runs.get(key).push(item);
    }
    return [...runs.entries()].map(([key, members]) => {
      if (members.length === 1) {
        return members[0];
      }
      const [first] = members;
      const capacity = row.info?.capacities?.[first.combine?.[0]];
      const count = capacity ? `${members.length}/${capacity}` : String(members.length);
      return {
        ...first,
        id: `run-${key}`,
        recordId: null,
        code: "",
        name: `${first.combine?.[1] || ""} · ${count}`,
        subtitle: "",
        members,
      };
    });
  }

  groupOf(value, groupField) {
    if (value === false || value === undefined) {
      return [false, _t("Unassigned / None")];
    }
    if (Array.isArray(value)) {
      return [value[0], value[1]];
    }
    const selection = this.meta.fields[groupField]?.selection;
    const option = selection?.find(([key]) => key === value);
    return [value, option ? option[1] : value];
  }

  hasData() {
    return this.data.rows.length > 0;
  }
}
