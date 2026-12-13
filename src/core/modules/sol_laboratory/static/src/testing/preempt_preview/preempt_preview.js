import { Component, onWillUnmount, proxy, untrack, useEffect, useProps } from "@odoo/owl";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { assignLanes, percentOf } from "../../views/timeline/timeline_utils";

const { DateTime } = luxon;

const WIZARD_MODEL = "medilab.machine.booking.preempt";
const DEBOUNCE_MILLISECONDS = 200;
const LANE_HEIGHT = 26;
const HOUR = 3600000;
// Wide enough per hour for a run's label to show; a longer window scrolls.
const HOUR_WIDTH = 24;
const PRIORITIES = { urgent: _t("Urgent"), due_soon: _t("Due soon"), normal: _t("Normal") };

const parse = (value) => (value ? deserializeDateTime(value) : null);
const idOf = (value) => (value && typeof value === "object" ? value.id : value) || false;

// The bookings the Lab Head may preempt for the priority test, on the timeline of their machines up to the test's due
// date: a click chooses one, and the verdict says what preempting it frees.
export class PreemptPreview extends Component {
  static template = "sol_laboratory.PreemptPreview";
  props = useProps({ ...standardWidgetProps });

  setup() {
    this.orm = useService("orm");
    this.state = proxy({ preview: null, loading: false });
    this.request = 0;
    useEffect(() => {
      const data = this.props.record.data;
      const args = [idOf(data.booking_id), idOf(data.priority_test_id)];
      untrack(() => this.schedule(args));
    });
    onWillUnmount(() => clearTimeout(this.timer));
  }

  schedule(args) {
    clearTimeout(this.timer);
    this.state.loading = true;
    this.timer = setTimeout(() => this.load(args), DEBOUNCE_MILLISECONDS);
  }

  async load(args) {
    const request = ++this.request;
    const preview = await this.orm.call(WIZARD_MODEL, "get_preview", args);
    if (request !== this.request) {
      return;
    }
    this.state.preview = preview;
    this.state.loading = false;
  }

  get preview() {
    return this.state.preview;
  }

  get range() {
    return { start: parse(this.preview.window_start).toMillis(), end: parse(this.preview.window_end).toMillis() };
  }

  get stripStyle() {
    const { start, end } = this.range;
    return `--o-preempt-lane-width: ${Math.round(((end - start) / HOUR) * HOUR_WIDTH)}px`;
  }

  get dueLabel() {
    return this.preview.due ? _t("Due %s", parse(this.preview.due).toLocaleString(DateTime.DATETIME_MED)) : "";
  }

  get ticks() {
    const { start, end } = this.range;
    const step = end - start > 3 * 24 * HOUR ? 24 * HOUR : end - start > 30 * HOUR ? 6 * HOUR : 2 * HOUR;
    const format = step >= 24 * HOUR ? "ccc d" : "ccc HH:mm";
    const ticks = [];
    for (let tick = start + step - (start % step); tick < end; tick += step) {
      ticks.push({ key: tick, left: percentOf(tick, start, end), label: DateTime.fromMillis(tick).toFormat(format) });
    }
    return ticks;
  }

  get lanes() {
    return this.preview.lanes.map((lane) => {
      const items = lane.items.map((item) => ({
        ...item,
        start: parse(item.start).toMillis(),
        end: parse(item.end).toMillis(),
      }));
      const count = assignLanes(items);
      return { ...lane, items, height: count * LANE_HEIGHT + 6 };
    });
  }

  get dueVisible() {
    if (!this.preview.due) {
      return false;
    }
    const due = parse(this.preview.due).toMillis();
    const { start, end } = this.range;
    return due > start && due < end;
  }

  dueStyle() {
    const { start, end } = this.range;
    return `left: ${percentOf(parse(this.preview.due).toMillis(), start, end)}%`;
  }

  spanStyle(item) {
    const { start, end } = this.range;
    const left = percentOf(item.start, start, end);
    const right = percentOf(item.end, start, end);
    return `left: ${left}%; width: ${Math.max(right - left, 0.8)}%; top: ${item.lane * LANE_HEIGHT + 3}px`;
  }

  itemClass(item) {
    return {
      o_booking_preview_item: true,
      o_preempt_preview_candidate: item.candidate,
      [`o_preempt_preview_${item.priority}`]: true,
      o_preempt_preview_chosen: item.chosen,
    };
  }

  itemTitle(item) {
    const times = `${DateTime.fromMillis(item.start).toFormat("ccc HH:mm")} – ${DateTime.fromMillis(item.end).toFormat("HH:mm")}`;
    const due = item.due ? _t("Due %s", parse(item.due).toLocaleString(DateTime.DATETIME_MED)) : "";
    return [item.label, PRIORITIES[item.priority], item.person, times, due].filter(Boolean).join(" · ");
  }

  choose(item) {
    if (item.candidate && !item.chosen) {
      this.props.record.update({ booking_id: { id: item.id, display_name: item.name } });
    }
  }
}

registry.category("view_widgets").add("preempt_preview", {
  component: PreemptPreview,
  fieldDependencies: [
    { name: "booking_id", type: "many2one", relation: "medilab.machine.booking" },
    { name: "priority_test_id", type: "many2one", relation: "medilab.sample.test" },
  ],
});
