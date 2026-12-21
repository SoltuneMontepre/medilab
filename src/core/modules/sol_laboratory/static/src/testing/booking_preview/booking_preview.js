import { Component, onWillUnmount, proxy, untrack, useEffect, useProps } from "@odoo/owl";
import { deserializeDateTime, serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { assignLanes, percentOf } from "../../views/timeline/timeline_utils";

const { DateTime } = luxon;

const WIZARD_MODEL = "medilab.machine.booking.book";
const DEBOUNCE_MILLISECONDS = 300;
const LANE_HEIGHT = 26;
const HOUR = 3600000;
const VERDICTS = {
  free: { tone: "success", icon: "check_circle", title: _t("Free") },
  joins: { tone: "info", icon: "stacks", title: _t("Joins a run") },
  late: { tone: "warning", icon: "schedule", title: _t("Misses the due date") },
  conflict: { tone: "danger", icon: "block", title: _t("Not free") },
  incomplete: { tone: "secondary", icon: "info", title: _t("Preview") },
};

const parse = (value) => (value ? deserializeDateTime(value) : null);
const idOf = (value) => (value && typeof value === "object" ? value.id : value) || false;

// What the chosen slot would do, worked out again as the machine, tester or start change: free, sharing a run of the
// same method, missing the test's due date or not free, with the machine's and the tester's bookings around it.
export class BookingPreview extends Component {
  static template = "sol_laboratory.BookingPreview";
  props = useProps({ ...standardWidgetProps });

  setup() {
    this.orm = useService("orm");
    this.state = proxy({
      preview: null,
      loading: false,
      hoverMs: null,
      dragStartMs: null,
    });
    this.dragging = false;
    this.dragOffsetMs = 0;
    this.dragLaneRect = null;
    this.request = 0;
    useEffect(() => {
      const data = this.props.record.data;
      const args = [
        idOf(data.booking_id),
        idOf(data.machine_id),
        idOf(data.person_id),
        data.starts_at ? serializeDateTime(data.starts_at) : false,
      ];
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

  get verdict() {
    return VERDICTS[this.preview?.verdict] || VERDICTS.incomplete;
  }

  get hasStrip() {
    return Boolean(this.preview?.window_start);
  }

  get range() {
    return { start: parse(this.preview.window_start).toMillis(), end: parse(this.preview.window_end).toMillis() };
  }

  get slotLabel() {
    const start = parse(this.preview.start);
    const end = parse(this.preview.end);
    const sameDay = start.hasSame(end, "day");
    return `${start.toLocaleString(DateTime.DATETIME_MED)} – ${end.toLocaleString(
      sameDay ? DateTime.TIME_SIMPLE : DateTime.DATETIME_MED,
    )}`;
  }

  get dueLabel() {
    return this.preview.due ? _t("Due %s", parse(this.preview.due).toLocaleString(DateTime.DATETIME_MED)) : "";
  }

  get earliestLabel() {
    return this.preview.earliest ? parse(this.preview.earliest).toLocaleString(DateTime.DATETIME_MED) : "";
  }

  get ticks() {
    const { start, end } = this.range;
    const step = end - start > 30 * HOUR ? 6 * HOUR : HOUR;
    const ticks = [];
    for (let tick = start + step - (start % step); tick < end; tick += step) {
      const dt = DateTime.fromMillis(tick);
      ticks.push({
        key: tick,
        left: percentOf(tick, start, end),
        label: dt.toFormat("HH:mm"),
        major: dt.hour % 2 === 0,
      });
    }
    return ticks;
  }

  get activeSlot() {
    const origStart = parse(this.preview.start).toMillis();
    const origEnd = parse(this.preview.end).toMillis();
    const duration = Math.max(origEnd - origStart, 15 * 60000);
    if (this.state.dragStartMs !== null) {
      return { start: this.state.dragStartMs, end: this.state.dragStartMs + duration };
    }
    return { start: origStart, end: origEnd };
  }

  formatTime(ms) {
    return DateTime.fromMillis(ms).toFormat("HH:mm");
  }

  get hoverStyle() {
    if (this.state.hoverMs === null || !this.hasStrip) {
      return "";
    }
    const { start, end } = this.range;
    return `left: ${percentOf(this.state.hoverMs, start, end)}%`;
  }

  get hoverLabel() {
    if (this.state.hoverMs === null) {
      return "";
    }
    if (this.state.dragStartMs !== null) {
      const slot = this.activeSlot;
      return `${this.formatTime(slot.start)} – ${this.formatTime(slot.end)}`;
    }
    return this.formatTime(this.state.hoverMs);
  }

  get lanes() {
    const slot = this.activeSlot;
    return this.preview.lanes.map((lane) => {
      const items = lane.items.map((item) => {
        const s = parse(item.start).toMillis();
        const e = parse(item.end).toMillis();
        const timeRange = `${this.formatTime(s)}–${this.formatTime(e)}`;
        return {
          ...item,
          start: s,
          end: e,
          timeRange,
          overlaps: s < slot.end && e > slot.start,
        };
      });
      const slotRange = `${this.formatTime(slot.start)}–${this.formatTime(slot.end)}`;
      items.push({
        id: "slot",
        slot: true,
        ...slot,
        timeRange: slotRange,
        label: `${slotRange}`,
      });
      const count = assignLanes(items);
      return {
        ...lane,
        title: lane.kind === "machine" ? _t("Machine") : _t("Tester"),
        items,
        height: count * LANE_HEIGHT + 6,
        downtimes: lane.downtimes.map((downtime) => ({
          start: parse(downtime.start).toMillis(),
          end: parse(downtime.end).toMillis(),
        })),
      };
    });
  }

  dueStyle() {
    const { start, end } = this.range;
    return `left: ${percentOf(parse(this.preview.due).toMillis(), start, end)}%`;
  }

  get dueVisible() {
    if (!this.preview.due) {
      return false;
    }
    const due = parse(this.preview.due).toMillis();
    const { start, end } = this.range;
    return due > start && due < end;
  }

  spanStyle(item, lane) {
    const { start, end } = this.range;
    const left = percentOf(item.start, start, end);
    const right = percentOf(item.end, start, end);
    const top = item.lane === undefined ? 0 : item.lane * LANE_HEIGHT + 3;
    return `left: ${left}%; width: ${Math.max(right - left, 0.8)}%; top: ${top}px`;
  }

  itemClass(item) {
    if (item.slot) {
      return `o_booking_preview_slot o_booking_preview_slot_${this.preview.verdict}`;
    }
    return {
      o_booking_preview_item: true,
      o_booking_preview_shared: item.shared,
      o_booking_preview_clash: item.overlaps && this.preview.verdict === "conflict",
    };
  }

  itemLabel(item) {
    if (item.slot) {
      return item.timeRange;
    }
    const base = item.label || _t("Booked");
    return `${base} (${item.timeRange})`;
  }

  snapMs(raw) {
    const step = 15 * 60000;
    return Math.round(raw / step) * step;
  }

  msFromEvent(ev, rect) {
    const ratio = Math.min(Math.max((ev.clientX - rect.left) / rect.width, 0), 1);
    const { start, end } = this.range;
    return this.snapMs(start + ratio * (end - start));
  }

  onLanePointerDown(ev) {
    if (!this.hasStrip || ev.button !== 0) {
      return;
    }
    const lane = ev.currentTarget;
    const rect = lane.getBoundingClientRect();
    if (!rect.width) {
      return;
    }
    const clickedSlot = ev.target.closest(".o_booking_preview_slot");
    const pointerMs = this.msFromEvent(ev, rect);
    const slot = this.activeSlot;
    this.dragging = true;
    this.dragLaneRect = rect;
    this.dragOffsetMs = clickedSlot ? pointerMs - slot.start : 0;
    this.state.dragStartMs = this.snapMs(pointerMs - this.dragOffsetMs);
    this.state.hoverMs = this.state.dragStartMs;
    lane.setPointerCapture?.(ev.pointerId);
  }

  onLanePointerMove(ev) {
    if (!this.hasStrip) {
      return;
    }
    const rect = this.dragging && this.dragLaneRect ? this.dragLaneRect : ev.currentTarget.getBoundingClientRect();
    if (!rect.width) {
      return;
    }
    const pointerMs = this.msFromEvent(ev, rect);
    if (this.dragging) {
      const nextStart = this.snapMs(pointerMs - this.dragOffsetMs);
      this.state.dragStartMs = nextStart;
      this.state.hoverMs = nextStart;
    } else {
      this.state.hoverMs = pointerMs;
    }
  }

  onLanePointerUp(ev) {
    if (!this.dragging) {
      return;
    }
    ev.currentTarget.releasePointerCapture?.(ev.pointerId);
    const chosen = this.state.dragStartMs;
    this.dragging = false;
    this.dragLaneRect = null;
    this.dragOffsetMs = 0;
    if (chosen !== null) {
      this.props.record.update({ starts_at: DateTime.fromMillis(chosen) });
    }
    this.state.dragStartMs = null;
  }

  onLanePointerLeave() {
    if (!this.dragging) {
      this.state.hoverMs = null;
    }
  }

  useEarliest() {
    this.props.record.update({ starts_at: parse(this.preview.earliest) });
  }

  shiftStart(unit, amount) {
    const current = this.props.record.data.starts_at || parse(this.preview?.start);
    if (!current) {
      return;
    }
    this.props.record.update({ starts_at: current.plus({ [unit]: amount }) });
  }
}

registry.category("view_widgets").add("booking_preview", {
  component: BookingPreview,
  fieldDependencies: [
    { name: "booking_id", type: "many2one", relation: "medilab.machine.booking" },
    { name: "machine_id", type: "many2one", relation: "medilab.machine" },
    { name: "person_id", type: "many2one", relation: "medilab.person" },
    { name: "starts_at", type: "datetime", readonly: false },
  ],
});
