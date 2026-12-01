import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { deserializeDate, deserializeDateTime, serializeDate, serializeDateTime } from "@web/core/l10n/dates";
import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";
import { COUNT } from "./trend_arch_parser";

const { DateTime } = luxon;

export const INTERVALS = ["day", "week", "month", "quarter", "year"];
// Aggregators whose empty period is zero; any other, such as an average, leaves the period without a value.
const ADDITIVE = new Set(["sum", "count", "count_distinct"]);
const DATE_TYPES = new Set(["date", "datetime"]);
const LOWER_OPERATORS = new Set([">=", ">"]);
const UPPER_OPERATORS = new Set(["<", "<="]);
// The first and last day a report shows without a date filter, as ISO dates, such as a chosen period's.
export const RANGE_FROM = "trend_date_from";
export const RANGE_TO = "trend_date_to";

// Reads one value per measure and period of the date field, in total and per group of the search's group-bys.
export class TrendModel extends Model {
  setup(params) {
    this.meta = params;
    this.searchParams = null;
    this.keepLast = new KeepLast();
    this.data = { periods: [], cards: [], range: null, interval: "month", seriesGroupBy: [] };
  }

  // A later search replaces an earlier one still loading, so the cards never mix two searches.
  async load(searchParams) {
    const data = await this.keepLast.add(this.fetch(searchParams));
    this.searchParams = searchParams;
    this.data = data;
  }

  hasData() {
    return this.data.periods.length > 0;
  }

  get dateField() {
    return this.meta.fields[this.meta.dateField];
  }

  // The interval of a search group-by on the date field, or a month.
  intervalOf(searchParams) {
    for (const spec of searchParams.groupBy) {
      const [fieldName, interval] = spec.split(":");
      if (fieldName === this.meta.dateField) {
        return INTERVALS.includes(interval) ? interval : "month";
      }
    }
    return "month";
  }

  seriesGroupByOf(searchParams) {
    return searchParams.groupBy.filter((spec) => spec.split(":")[0] !== this.meta.dateField);
  }

  // Without a filter on any date of the records: the days the context names, else the last months of the arch.
  defaultRangeOf(searchParams) {
    const filtersDates = new Domain(searchParams.domain)
      .toList()
      .some((leaf) => Array.isArray(leaf) && DATE_TYPES.has(this.meta.fields[leaf[0]]?.type));
    if (filtersDates) {
      return null;
    }
    const { [RANGE_FROM]: from, [RANGE_TO]: to } = searchParams.context;
    if (from && to) {
      return { start: DateTime.fromISO(from), end: DateTime.fromISO(to).plus({ days: 1 }) };
    }
    const end = DateTime.local().startOf("month").plus({ months: 1 });
    return { start: end.minus({ months: this.meta.months }), end };
  }

  rangeDomain({ start, end }) {
    const serialize = this.dateField.type === "date" ? serializeDate : serializeDateTime;
    const field = this.meta.dateField;
    return new Domain([
      [field, ">=", serialize(start)],
      [field, "<", serialize(end)],
    ]);
  }

  dateLeaves(domain) {
    return new Domain(domain).toList().filter((leaf) => Array.isArray(leaf) && leaf[0] === this.meta.dateField);
  }

  parseDate(value) {
    let date = this.dateField.type === "datetime" ? deserializeDateTime(value) : DateTime.invalid("date");
    if (!date.isValid) {
      date = deserializeDate(value.slice(0, 10));
    }
    return date.isValid ? date : null;
  }

  // The first and last day the search's own date conditions allow, where they say.
  searchBounds(searchParams) {
    if (new Domain(searchParams.domain).toList().some((item) => item === "|" || item === "!")) {
      return { lower: null, upper: null };
    }
    const lowers = [];
    const uppers = [];
    for (const [, operator, value] of this.dateLeaves(searchParams.domain)) {
      const date = typeof value === "string" ? this.parseDate(value) : null;
      if (date && LOWER_OPERATORS.has(operator)) {
        lowers.push(date);
      } else if (date && UPPER_OPERATORS.has(operator)) {
        uppers.push(operator === "<" ? date.minus({ milliseconds: 1 }) : date);
      }
    }
    return { lower: DateTime.min(...lowers) || null, upper: DateTime.max(...uppers) || null };
  }

  // Weeks start on the day of the user's language, as Odoo groups them.
  startOfPeriod(date, interval) {
    return date.startOf(interval, { useLocaleWeeks: true });
  }

  periodsBetween(first, last, interval) {
    const periods = [];
    for (let period = this.startOfPeriod(first, interval); period <= last; period = period.plus({ [`${interval}s`]: 1 })) {
      periods.push(period);
    }
    return periods;
  }

  periodKey(groupValue, interval) {
    if (!groupValue) {
      return null;
    }
    const start = this.parseDate(groupValue[0]);
    return start ? this.startOfPeriod(start, interval).toISODate() : null;
  }

  fieldOf(measure) {
    return measure.name === COUNT ? { type: "integer", aggregator: "count" } : this.meta.fields[measure.name];
  }

  aggregateOf(measure) {
    const field = this.fieldOf(measure);
    return field.type === "many2one" ? "count_distinct" : field.aggregator || "sum";
  }

  groupLabel(spec, value) {
    const fieldName = spec.split(":")[0];
    const field = this.meta.fields[fieldName];
    if (value === false || value === null || value === undefined) {
      return field.type === "boolean" ? _t("No") : field.falsy_value_label || _t("None");
    }
    if (Array.isArray(value)) {
      return value[1];
    }
    if (field.type === "selection") {
      return field.selection.find(([key]) => key === value)?.[1] || String(value);
    }
    if (field.type === "boolean") {
      return value ? _t("Yes") : _t("No");
    }
    return String(value);
  }

  // The range's periods, else those from the search's bounds or the records' periods, up to the current one unless
  // later periods have records.
  periodsOf(keys, range, { lower, upper }, interval) {
    if (range) {
      return this.periodsBetween(range.start, range.end.minus({ milliseconds: 1 }), interval);
    }
    const first = lower || (keys.length && DateTime.fromISO(keys[0]));
    const lastRecord = keys.length ? DateTime.fromISO(keys.at(-1)) : null;
    const now = DateTime.local();
    let last = upper || lastRecord;
    if (last && last > now) {
      last = DateTime.max(lastRecord || now, now);
    }
    return first && last && this.startOfPeriod(first, interval) <= last ? this.periodsBetween(first, last, interval) : [];
  }

  async fetch(searchParams) {
    const { measures, resModel } = this.meta;
    const interval = this.intervalOf(searchParams);
    const dateSpec = `${this.meta.dateField}:${interval}`;
    const seriesSpecs = this.seriesGroupByOf(searchParams);
    const range = this.defaultRangeOf(searchParams);
    const { lower, upper } = this.searchBounds(searchParams);
    const aggregates = measures.map((measure) => (measure.name === COUNT ? COUNT : `${measure.name}:${this.aggregateOf(measure)}`));
    const domain = range ? Domain.and([searchParams.domain, this.rangeDomain(range)]).toList() : searchParams.domain;
    const { context } = searchParams;
    const read = (groupBy) => this.orm.formattedReadGroup(resModel, domain, groupBy, [...new Set([COUNT, ...aggregates])], { context });
    const [totals, grouped] = await Promise.all([read([dateSpec]), seriesSpecs.length ? read([dateSpec, ...seriesSpecs]) : Promise.resolve([])]);

    const keys = totals
      .map((group) => this.periodKey(group[dateSpec], interval))
      .filter(Boolean)
      .sort();
    const periods = this.periodsOf(keys, range, { lower, upper }, interval);
    const index = new Map(periods.map((period, position) => [period.toISODate(), position]));

    const cards = measures.map((measure, position) => {
      const empty = ADDITIVE.has(this.aggregateOf(measure)) ? 0 : null;
      const valuesOf = (groups) => {
        const values = periods.map(() => empty);
        for (const group of groups) {
          const at = index.get(this.periodKey(group[dateSpec], interval));
          const value = group[aggregates[position]];
          if (at !== undefined && typeof value === "number") {
            values[at] = value;
          }
        }
        return values;
      };
      const series = new Map();
      for (const group of grouped) {
        const key = JSON.stringify(seriesSpecs.map((spec) => group[spec]));
        if (!series.has(key)) {
          series.set(key, { label: seriesSpecs.map((spec) => this.groupLabel(spec, group[spec])).join(" / "), groups: [] });
        }
        series.get(key).groups.push(group);
      }
      const seen = new Map();
      return {
        measure,
        values: valuesOf(totals),
        series: [...series.values()].map(({ label, groups }) => {
          const count = (seen.get(label) || 0) + 1;
          seen.set(label, count);
          return { label: count > 1 ? `${label} (${count})` : label, values: valuesOf(groups) };
        }),
      };
    });
    return { periods, cards, range, interval, seriesGroupBy: seriesSpecs };
  }
}
