import { Component, onWillStart, proxy, untrack, useEffect, useProps } from "@odoo/owl";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { assignLanes, percentOf } from "../../views/timeline/timeline_utils";

const { DateTime } = luxon;

const BOOKING_MODEL = "medilab.machine.booking";
const LANE_HEIGHT = 30;
const HOUR = 3600000;

const parse = (value) => (value ? deserializeDateTime(value).toMillis() : null);

// The schedule before and after a plan revision on the machines it touches: each move from its old slot to its new
// one, coloured by what it does to its test's due date, with the other bookings and the times the machines and testers
// cannot be used.
export class ScheduleDiff extends Component {
  static template = "sol_laboratory.ScheduleDiff";
  props = useProps({ ...standardWidgetProps });

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.state = proxy({ data: null, mode: "overlay", loadedFor: null });
    onWillStart(() => this.load(this.props.record.resId));
    useEffect(() => {
      const resId = this.props.record.resId;
      const status = this.props.record.data.status;
      untrack(() => {
        if (this.state.loadedFor !== `${resId}:${status}`) {
          this.load(resId);
        }
      });
    });
  }

  async load(resId) {
    if (!resId) {
      this.state.data = null;
      return;
    }
    const data = await this.orm.call(this.props.record.resModel, "get_schedule_diff", [[resId]]);
    this.state.loadedFor = `${resId}:${this.props.record.data.status}`;
    this.state.data = data;
  }

  get data() {
    return this.state.data;
  }

  get modes() {
    return [
      { key: "overlay", label: _t("Diff Overlay") },
      { key: "current", label: _t("Current") },
      { key: "proposed", label: _t("Proposed") },
    ];
  }

  get range() {
    return { start: parse(this.data.start), end: parse(this.data.end) };
  }

  get chips() {
    const summary = this.data.summary;
    const atRisk = summary.at_risk === 1 ? _t("1 deadline at risk") : _t("%s deadlines at risk", summary.at_risk);
    const conflicts = summary.conflicts === 1 ? _t("1 conflict") : _t("%s conflicts", summary.conflicts);
    const saved = summary.runs_saved === 1 ? _t("1 run saved") : _t("%s runs saved", summary.runs_saved);
    const chips = [];
    if (summary.urgent) {
      chips.push({ key: "urgent", icon: "priority_high", tone: "danger", label: _t("%s urgent", summary.urgent) });
    }
    chips.push({ key: "shifted", icon: "swap_horiz", tone: "success", label: _t("%s shifted", summary.shifted) });
    if (summary.held_back) {
      chips.push({ key: "held", icon: "back_hand", tone: "warning", label: _t("%s held back", summary.held_back) });
    }
    if (summary.at_risk) {
      chips.push({ key: "risk", icon: "schedule", tone: "warning", label: atRisk });
    }
    if (summary.conflicts) {
      chips.push({ key: "conflict", icon: "block", tone: "danger", label: conflicts });
    }
    if (summary.runs_saved) {
      chips.push({ key: "saved", icon: "stacks", tone: "info", label: saved });
    }
    if (summary.longest_shift) {
      chips.push({
        key: "longest",
        icon: "timer",
        tone: "secondary",
        label: _t("Longest shift %s", this.duration(summary.longest_shift)),
      });
    }
    return chips;
  }

  get headline() {
    const summary = this.data.summary;
    if (summary.conflicts) {
      return { tone: "danger", text: _t("Some moves conflict with bookings placed by hand; they stay where they are.") };
    }
    if (summary.held_back || summary.at_risk) {
      return { tone: "warning", text: _t("Some tests would finish after their due date; check them before approving.") };
    }
    return { tone: "success", text: _t("Every moved booking still finishes before its due date.") };
  }

  duration(minutes) {
    const hours = Math.floor(minutes / 60);
    const rest = Math.round(minutes % 60);
    if (!hours) {
      return _t("%s min", rest);
    }
    return rest ? _t("%(hours)s h %(minutes)s min", { hours, minutes: rest }) : _t("%s h", hours);
  }

  get ticks() {
    const { start, end } = this.range;
    const span = end - start;
    const step = span <= 30 * HOUR ? 2 * HOUR : span <= 4 * 24 * HOUR ? 6 * HOUR : 24 * HOUR;
    const first = DateTime.fromMillis(start).startOf("hour");
    const ticks = [];
    for (let tick = first.toMillis() + step - (first.toMillis() % step); tick < end; tick += step) {
      const moment = DateTime.fromMillis(tick);
      ticks.push({
        key: tick,
        left: percentOf(tick, start, end),
        label:
          moment.hour === 0 || step >= 24 * HOUR
            ? moment.toLocaleString({ weekday: "short", day: "numeric" })
            : moment.toFormat("HH:mm"),
      });
    }
    return ticks;
  }

  get nowLeft() {
    const { start, end } = this.range;
    const now = Date.now();
    return now > start && now < end ? percentOf(now, start, end) : null;
  }

  // The bars of each machine for the chosen mode, stacked on lanes so that none hide another.
  get rows() {
    const mode = this.state.mode;
    const rows = new Map(this.data.machines.map((machine) => [machine.id, { ...machine, items: [], bands: [] }]));
    const push = (machineId, item) => rows.get(machineId)?.items.push(item);
    for (const other of this.data.others) {
      push(other.machine_id, {
        key: `other-${other.id}`,
        kind: other.priority === "urgent" ? "priority" : "other",
        start: parse(other.start),
        end: parse(other.end),
        label: other.readable ? other.code : _t("Booked"),
        tooltip: other.readable
          ? [other.code, other.parameter, other.person].filter(Boolean).join(" · ")
          : _t("Booked"),
        bookingId: other.readable ? other.id : null,
      });
    }
    for (const move of this.data.moves) {
      const stays = ["held_back", "conflict"].includes(move.status);
      const tooltip = this.moveTooltip(move);
      const old = { start: parse(move.old_start), end: parse(move.old_end), machine: move.previous_machine_id };
      const next = { start: parse(move.new_start), end: parse(move.new_end), machine: move.machine_id };
      const base = { label: move.code, tooltip, bookingId: move.booking_id, consequence: move.consequence };
      if (mode === "current") {
        if (old.start) {
          push(old.machine, { ...base, key: `move-${move.id}`, kind: "current", ...old });
        }
        continue;
      }
      if (mode === "proposed") {
        const slot = stays && old.start ? old : next;
        push(slot.machine, { ...base, key: `move-${move.id}`, kind: "move", ...slot });
        continue;
      }
      if (old.start) {
        push(old.machine, { ...base, key: `old-${move.id}`, kind: stays ? "move" : "ghost", ...old });
      }
      push(next.machine, {
        ...base,
        key: `new-${move.id}`,
        kind: stays ? "would" : "move",
        ...next,
        arrowFrom: old.start && old.machine === next.machine && !stays ? old.end : null,
      });
    }
    for (const band of this.data.bands) {
      const targets = band.machine_id ? [rows.get(band.machine_id)].filter(Boolean) : [...rows.values()];
      for (const row of targets) {
        row.bands.push({ ...band, startAt: parse(band.start), endAt: parse(band.end) });
      }
    }
    for (const row of rows.values()) {
      row.items = row.items.filter((item) => item.start && item.end);
      row.lanes = assignLanes(row.items);
    }
    return [...rows.values()];
  }

  moveTooltip(move) {
    const format = (value) => (value ? deserializeDateTime(value).toLocaleString(DateTime.DATETIME_MED) : "—");
    const lines = [
      [move.code, move.parameter].filter(Boolean).join(" · "),
      move.person,
      _t("From %(old)s to %(new)s", { old: format(move.old_start), new: format(move.new_start) }),
    ];
    if (move.due) {
      lines.push(_t("Due %s", format(move.due)));
    }
    lines.push(this.consequenceLabel(move));
    return lines.filter(Boolean).join("\n");
  }

  consequenceLabel(move) {
    if (move.status === "conflict") {
      return _t("Conflict: the booking was placed by hand and is not moved.");
    }
    if (move.status === "held_back") {
      return _t("Held back: it would finish after its due date, so it keeps its slot until the customer agrees.");
    }
    if (move.consequence === "risk") {
      return _t("Deadline at risk: it would finish after its due date.");
    }
    return _t("Safe: it still finishes before its due date.");
  }

  rowStyle(row) {
    return `height: ${row.lanes * LANE_HEIGHT + 8}px`;
  }

  itemStyle(item) {
    const { start, end } = this.range;
    const left = percentOf(item.start, start, end);
    const right = percentOf(item.end, start, end);
    return `left: ${left}%; width: ${Math.max(right - left, 0.6)}%; top: ${item.lane * LANE_HEIGHT + 4}px`;
  }

  arrowStyle(item) {
    const { start, end } = this.range;
    const left = percentOf(item.arrowFrom, start, end);
    const right = percentOf(item.start, start, end);
    return `left: ${Math.min(left, right)}%; width: ${Math.abs(right - left)}%; top: ${item.lane * LANE_HEIGHT + 17}px`;
  }

  bandStyle(band) {
    const { start, end } = this.range;
    const left = percentOf(band.startAt, start, end);
    const right = percentOf(band.endAt, start, end);
    return `left: ${left}%; width: ${right - left}%`;
  }

  itemClass(item) {
    return `o_schedule_diff_item o_schedule_diff_${item.kind} o_schedule_diff_${item.consequence || "neutral"}`;
  }

  async openBooking(item) {
    if (!item.bookingId) {
      return;
    }
    await this.action.doAction({
      type: "ir.actions.act_window",
      res_model: BOOKING_MODEL,
      res_id: item.bookingId,
      views: [[false, "form"]],
      target: "current",
    });
  }
}

registry.category("view_widgets").add("schedule_diff", {
  component: ScheduleDiff,
  fieldDependencies: [{ name: "status", type: "selection" }],
});
