import { Component, proxy, t, useProps } from "@odoo/owl";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { percentOf } from "./timeline_utils";

const { DateTime } = luxon;

const LANE_HEIGHT = 36;
const STATUS_CLASSES = {
  open: "o_timeline_item_waiting",
  assigned: "o_timeline_item_assigned",
  in_progress: "o_timeline_item_forward",
  done: "o_timeline_item_finished",
  cancelled: "o_timeline_item_stopped",
  proposed: "o_timeline_item_waiting",
  scheduled: "o_timeline_item_forward",
};
const ROW_STATE_CLASSES = {
  available: "text-bg-success",
  busy: "text-bg-primary",
  overrun: "text-bg-danger",
  maintenance: "text-bg-warning",
  calibration_overdue: "text-bg-danger",
  under_repair: "text-bg-warning",
  retired: "text-bg-secondary",
};

export class TimelineRenderer extends Component {
  static template = "sol_laboratory.TimelineRenderer";
  props = useProps({
    model: t.object(),
    openRecord: t.function(),
  });

  setup() {
    this.state = proxy({ run: null });
  }

  get model() {
    return this.props.model;
  }

  get perspectives() {
    const { perspectives, fields } = this.model.meta;
    const hideAssignee = Boolean(this.model.searchParams?.context?.hide_assignee);
    const visible = perspectives.filter((field) => !(hideAssignee && field === "assignee_id"));
    if (visible.length < 2) {
      return [];
    }
    return visible.map((field) => ({ key: field, label: fields[field]?.string || field }));
  }

  get outsideRecordsLabel() {
    const count = this.model.data.outsideCount || 0;
    if (!count) {
      return "";
    }
    return count === 1 ? _t("1 item in other periods") : _t("%s items in other periods", count);
  }

  rowStateClass(row) {
    return ROW_STATE_CLASSES[row.info?.state] || "text-bg-secondary";
  }

  rowFreeLabel(row) {
    if (!row.info?.free_at || row.info.state === "available") {
      return "";
    }
    return _t("Free %s", deserializeDateTime(row.info.free_at).toLocaleString(DateTime.DATETIME_SHORT));
  }

  openItem(item) {
    if (item.members) {
      this.state.run = item;
      return;
    }
    this.state.run = null;
    this.props.openRecord(item.recordId);
  }

  openMember(member) {
    this.state.run = null;
    this.props.openRecord(member.recordId);
  }

  get scales() {
    return [
      { key: "day", label: _t("Day") },
      { key: "week", label: _t("Week") },
      { key: "month", label: _t("Month") },
    ];
  }

  get title() {
    const { start, end } = this.model.range;
    if (this.model.meta.scale === "day") {
      return start.toLocaleString({ weekday: "long", day: "numeric", month: "long", year: "numeric" });
    }
    if (this.model.meta.scale === "month") {
      return start.toLocaleString({ month: "long", year: "numeric" });
    }
    const last = end.minus({ days: 1 });
    return `${start.toLocaleString({ day: "numeric", month: "short" })} – ${last.toLocaleString(DateTime.DATE_MED)}`;
  }

  get ticks() {
    const { start, end } = this.model.range;
    const unit = this.model.meta.scale === "day" ? "hours" : "days";
    const count = Math.round(end.diff(start, unit)[unit]);
    const today = DateTime.local().startOf("day");
    return Array.from({ length: count }, (_, index) => {
      const tick = start.plus({ [unit]: index });
      return {
        key: tick.toMillis(),
        label: this.tickLabel(tick, unit),
        width: 100 / count,
        isToday: unit === "days" && tick.hasSame(today, "day"),
        isWeekend: unit === "days" && tick.weekday > 5,
      };
    });
  }

  tickLabel(tick, unit) {
    if (unit === "hours") {
      return tick.toFormat("HH");
    }
    if (this.model.meta.scale === "month") {
      return tick.toFormat("d");
    }
    return tick.toLocaleString({ weekday: "short", day: "numeric" });
  }

  get nowOffset() {
    const { start, end } = this.model.range;
    const now = DateTime.local();
    return now >= start && now < end ? percentOf(now.toMillis(), start.toMillis(), end.toMillis()) : null;
  }

  rowStyle(row) {
    return `min-height: ${Math.max(1, row.lanes) * LANE_HEIGHT + 10}px`;
  }

  itemClass(item) {
    return {
      [STATUS_CLASSES[item.status] || "o_timeline_item_forward"]: true,
      o_timeline_item_point: item.isPoint,
      o_timeline_item_run: Boolean(item.members),
      o_timeline_item_overrun: item.status === "in_progress" && item.end < DateTime.local().toMillis(),
      o_timeline_item_overdue:
        item.deadline && item.deadline < DateTime.local() && !["done", "cancelled"].includes(item.status),
    };
  }

  itemStyle(item) {
    const { start, end } = this.model.range;
    const left = percentOf(item.start, start.toMillis(), end.toMillis());
    const right = percentOf(item.end, start.toMillis(), end.toMillis());
    return `left: ${left}%; width: ${right - left}%; top: ${item.lane * LANE_HEIGHT + 5}px`;
  }

  itemTooltip(item) {
    const titleLine = item.code ? `${item.code} · ${item.name}` : item.name;
    const parts = [titleLine];
    if (item.members) {
      parts.push(...item.members.map((member) => (member.code ? `${member.code} · ${member.name}` : member.name)));
    }
    if (item.subtitle) {
      parts.push(item.subtitle);
    }
    if (!item.isPoint) {
      parts.push(item.startAt.toLocaleString(DateTime.DATETIME_MED));
    }
    if (item.deadline) {
      parts.push(_t("Deadline: %s", item.deadline.toLocaleString(DateTime.DATETIME_MED)));
    }
    return parts.join("\n");
  }
}
