import { Component, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const DAY = 24 * 60 * 60 * 1000;

function daysBetween(from, to) {
  return Math.round((Date.parse(to) - Date.parse(from)) / DAY);
}

// The order's way to its expected return date as a day track: testing, the safety margin or the standard turnaround as
// bars, days off shaded, and the pickup, the customer's date, the earliest priority date and the expected return as
// markers. Pointing at or focusing a day says what happens on it; a legend item highlights its part of the track.
export class ReturnTimelineField extends Component {
  static template = "sol_commerce.ReturnTimelineField";
  props = useProps({ ...standardFieldProps });

  setup() {
    this.state = proxy({ active: null, focus: null });
  }

  get data() {
    return this.props.record.data[this.props.name];
  }

  get priority() {
    const data = this.data;
    return data.earliest && data.earliest !== data.expected ? data.earliest : false;
  }

  column(date) {
    return daysBetween(this.data.start, date) + 1;
  }

  // The bars, each from its first to its last day.
  get bars() {
    const data = this.data;
    const last = data.days.length;
    const clamp = (value) => Math.max(1, Math.min(value, last));
    const bars = [];
    if (data.testing) {
      bars.push({ key: "testing", name: _t("Testing"), label: _t("Testing"), from: 1, to: clamp(this.column(data.testing)) });
      if (data.margin) {
        bars.push({
          key: "margin",
          name: _t("Safety margin"),
          label: _t("Safety margin (working days: %s)", data.margin),
          from: clamp(this.column(data.testing) + 1),
          to: clamp(this.column(data.expected)),
        });
      }
    } else if (data.turnaround) {
      bars.push({
        key: "turnaround",
        name: _t("Standard turnaround"),
        label: _t("Standard turnaround (working days: %s)", data.turnaround),
        from: 1,
        to: clamp(this.column(data.expected)),
      });
    }
    return bars;
  }

  // The runs of working days from one column to another, so a bar is not drawn on a day off.
  workingRuns(from, to) {
    const runs = [];
    let start = null;
    for (let column = from; column <= to + 1; column++) {
      const working = column <= to && this.data.days[column - 1]?.working;
      if (working && start === null) {
        start = column;
      } else if (!working && start !== null) {
        runs.push([start, column - 1]);
        start = null;
      }
    }
    return runs;
  }

  // The bars as drawn: one segment for each run of working days, the label on the first.
  get segments() {
    const segments = [];
    for (const bar of this.bars) {
      this.workingRuns(bar.from, bar.to).forEach(([from, to], index) => {
        segments.push({
          key: `${bar.key}_${from}`,
          bar: bar.key,
          label: index === 0 ? bar.name : "",
          title: bar.label,
          style: `grid-column: ${from} / ${to + 1};`,
        });
      });
    }
    return segments;
  }

  // The markers of each day, side by side when several fall on one day.
  get markerCells() {
    const data = this.data;
    const markers = [
      {
        key: "start",
        icon: "location_on",
        label: data.pickup ? _t("Sample pickup") : _t("Samples received from"),
        caption: data.pickup ? _t("Pickup") : _t("Samples"),
        date: data.start,
      },
    ];
    if (data.requested) {
      markers.push({
        key: "requested",
        icon: "flag",
        label: _t("Customer's date"),
        caption: _t("Customer"),
        date: data.requested,
      });
    }
    if (this.priority) {
      markers.push({
        key: "earliest",
        icon: "flash_on",
        label: _t("Earliest priority date"),
        caption: _t("Priority"),
        date: this.priority,
      });
    }
    markers.push({
      key: "expected",
      icon: "event_available",
      label: _t("Expected return"),
      caption: _t("Return"),
      date: data.expected,
    });
    const cells = new Map();
    for (const marker of markers) {
      const column = this.column(marker.date);
      if (column < 1 || column > data.days.length) {
        continue;
      }
      if (!cells.has(column)) {
        cells.set(column, { column, style: `grid-column: ${column};`, markers: [] });
      }
      cells.get(column).markers.push(marker);
    }
    return [...cells.values()];
  }

  // A line down the whole track on the customer's date and on the earliest priority date.
  get guides() {
    const guides = [];
    const length = this.data.days.length;
    for (const [key, date] of [
      ["requested", this.data.requested],
      ["earliest", this.priority],
    ]) {
      const column = date && this.column(date);
      if (column && column >= 1 && column <= length) {
        guides.push({ key, style: `grid-column: ${column};` });
      }
    }
    return guides;
  }

  get days() {
    return this.data.days.map((day, index) => ({
      ...day,
      index,
      column: index + 1,
      events: this.events(day),
      requested: day.date === this.data.requested,
      expected: day.date === this.data.expected,
    }));
  }

  // What happens on the day, for the line under the track.
  events(day) {
    const data = this.data;
    const column = this.column(day.date);
    const events = [];
    if (day.date === data.start) {
      events.push(data.pickup ? _t("Sample pickup") : _t("Samples received from"));
    }
    if (day.date === data.testing) {
      events.push(_t("Testing finishes"));
    }
    if (day.date === data.requested) {
      events.push(_t("Customer's date"));
    }
    if (day.date === this.priority) {
      events.push(_t("Earliest priority date"));
    }
    if (day.date === data.expected) {
      events.push(_t("Expected return"));
    }
    for (const bar of this.bars) {
      if (bar.from <= column && column <= bar.to) {
        events.push(bar.label);
      }
    }
    if (!day.working) {
      events.push(_t("Day off"));
    }
    return events;
  }

  // How the expected return, and a priority date, compare with the customer's date.
  get verdicts() {
    const data = this.data;
    if (!data.requested) {
      return [];
    }
    const verdicts = [];
    const late = daysBetween(data.requested, data.expected);
    if (late > 0) {
      verdicts.push({ tone: "danger", text: _t("%s days after the customer's date", late) });
    } else if (late < 0) {
      verdicts.push({ tone: "success", text: _t("%s days before the customer's date", -late) });
    } else {
      verdicts.push({ tone: "success", text: _t("On the customer's date") });
    }
    if (this.priority) {
      verdicts.push(
        this.priority <= data.requested
          ? { tone: "info", text: _t("As priority, the laboratory meets the customer's date") }
          : { tone: "warning", text: _t("As priority, %s days after the customer's date", daysBetween(data.requested, this.priority)) }
      );
    }
    return verdicts;
  }

  // The days between the customer's date and a late expected return.
  get lateStyle() {
    const data = this.data;
    if (!data.requested || data.requested >= data.expected) {
      return null;
    }
    const from = Math.max(1, this.column(data.requested) + 1);
    const to = Math.min(this.column(data.expected), data.days.length);
    return `grid-column: ${from} / ${to + 1};`;
  }

  get legend() {
    const items = [];
    if (this.data.requested) {
      items.push({ key: "requested", icon: "flag", label: _t("Customer's date") });
    }
    if (this.priority) {
      items.push({ key: "earliest", icon: "flash_on", label: _t("Earliest priority date") });
    }
    items.push({ key: "expected", icon: "event_available", label: _t("Expected return") });
    items.push(...this.bars.map((bar) => ({ key: bar.key, label: bar.name })));
    if (this.data.days.some((day) => !day.working)) {
      items.push({ key: "off", label: _t("Day off") });
    }
    return items;
  }

  get expectedDay() {
    return this.data.days.find((day) => day.date === this.data.expected);
  }

  get focusDay() {
    return this.state.focus === null ? null : this.days[this.state.focus];
  }

  toggle(key) {
    this.state.active = this.state.active === key ? null : key;
  }

  dimmed(key) {
    return Boolean(this.state.active) && this.state.active !== key;
  }
}

registry.category("fields").add("medilab_return_timeline", {
  component: ReturnTimelineField,
  supportedTypes: ["json"],
});
