import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { deserializeDate, deserializeDateTime, serializeDate, serializeDateTime } from "@web/core/l10n/dates";
import { Model } from "@web/model/model";
import { COUNT } from "./trend_arch_parser";

const { DateTime } = luxon;

export const INTERVALS = ["day", "week", "month", "quarter", "year"];
// Aggregators whose empty period is zero; any other, such as an average, leaves the period without a value.
const ADDITIVE = ["sum", "count", "count_distinct"];

// Reads one value per measure and period of the date field, in total and per group of the search's group-bys.
export class TrendModel extends Model {
  setup(params) {
    this.meta = params;
    this.searchParams = null;
    this.data = { periods: [], cards: [], range: null, interval: "month" };
  }

  async load(searchParams) {
    this.searchParams = searchParams;
    this.data = await this.fetch();
  }

  hasData() {
    return this.data.periods.length > 0;
  }

  get dateField() {
    return this.meta.fields[this.meta.dateField];
  }

  // The interval of a search group-by on the date field, or a month.
  get interval() {
    for (const spec of this.searchParams.groupBy) {
      const [fieldName, interval] = spec.split(":");
      if (fieldName === this.meta.dateField) {
        return INTERVALS.includes(interval) ? interval : "month";
      }
    }
    return "month";
  }

  get seriesGroupBy() {
    return this.searchParams.groupBy.filter((spec) => spec.split(":")[0] !== this.meta.dateField);
  }

  // The last months of the arch when the search does not filter the date field, else none.
  get defaultRange() {
    const leaves = this.dateLeaves(this.searchParams.domain);
    if (leaves.length) {
      return null;
    }
    const end = DateTime.local().startOf("month").plus({ months: 1 });
    return { start: end.minus({ months: this.meta.months }), end };
  }

  get domain() {
    const range = this.defaultRange;
    if (!range) {
      return this.searchParams.domain;
    }
    return Domain.and([this.searchParams.domain, this.rangeDomain(range)]).toList();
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
  searchBounds() {
    let lower = null;
    let upper = null;
    for (const [, operator, value] of this.dateLeaves(this.searchParams.domain)) {
      const date = typeof value === "string" ? this.parseDate(value) : null;
      if (!date) {
        continue;
      }
      if ([">=", ">"].includes(operator) && (!lower || date < lower)) {
        lower = date;
      } else if (["<", "<="].includes(operator)) {
        const last = operator === "<" ? date.minus({ milliseconds: 1 }) : date;
        if (!upper || last > upper) {
          upper = last;
        }
      }
    }
    return { lower, upper };
  }

  // Weeks start on the day of the user's language, as Odoo groups them.
  startOfPeriod(date) {
    return date.startOf(this.interval, { useLocaleWeeks: true });
  }

  periodsBetween(first, last) {
    const unit = this.interval;
    const periods = [];
    for (let period = this.startOfPeriod(first); period <= last; period = period.plus({ [`${unit}s`]: 1 })) {
      periods.push(period);
    }
    return periods;
  }

  periodKey(groupValue) {
    if (!groupValue) {
      return null;
    }
    const start = this.parseDate(groupValue[0]);
    return start ? this.startOfPeriod(start).toISODate() : null;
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

  async fetch() {
    const { measures, resModel } = this.meta;
    const dateSpec = `${this.meta.dateField}:${this.interval}`;
    const seriesSpecs = this.seriesGroupBy;
    const aggregates = measures.map((measure) => (measure.name === COUNT ? COUNT : `${measure.name}:${this.aggregateOf(measure)}`));
    const domain = this.domain;
    const context = this.searchParams.context;
    const read = (groupBy) => this.orm.formattedReadGroup(resModel, domain, groupBy, [...new Set([COUNT, ...aggregates])], { context });
    const [totals, grouped] = await Promise.all([read([dateSpec]), seriesSpecs.length ? read([dateSpec, ...seriesSpecs]) : Promise.resolve([])]);

    const range = this.defaultRange;
    let periods = [];
    const keys = totals
      .map((group) => this.periodKey(group[dateSpec]))
      .filter(Boolean)
      .sort();
    if (range) {
      periods = this.periodsBetween(range.start, range.end.minus({ milliseconds: 1 }));
    } else {
      const { lower, upper } = this.searchBounds();
      const first = lower || (keys.length && DateTime.fromISO(keys[0]));
      // Periods after the current one show only when they have records.
      const lastRecord = keys.length ? DateTime.fromISO(keys[keys.length - 1]) : null;
      const now = DateTime.local();
      let last = upper || lastRecord;
      if (last && last > now) {
        last = lastRecord && lastRecord > now ? DateTime.max(lastRecord, now) : now;
      }
      if (first && last && first <= last) {
        periods = this.periodsBetween(first, last);
      }
    }
    const index = new Map(periods.map((period, position) => [period.toISODate(), position]));

    const cards = measures.map((measure, position) => {
      const empty = ADDITIVE.includes(this.aggregateOf(measure)) ? 0 : null;
      const valuesOf = (groups) => {
        const values = periods.map(() => empty);
        for (const group of groups) {
          const at = index.get(this.periodKey(group[dateSpec]));
          const value = group[aggregates[position]];
          if (at !== undefined && typeof value === "number") {
            values[at] = value;
          }
        }
        return values;
      };
      const series = new Map();
      for (const group of grouped) {
        const label = seriesSpecs.map((spec) => this.groupLabel(spec, group[spec])).join(" / ");
        if (!series.has(label)) {
          series.set(label, []);
        }
        series.get(label).push(group);
      }
      return {
        measure,
        values: valuesOf(totals),
        series: [...series].map(([label, groups]) => ({ label, values: valuesOf(groups) })),
      };
    });
    return { periods, cards, range, interval: this.interval };
  }
}
