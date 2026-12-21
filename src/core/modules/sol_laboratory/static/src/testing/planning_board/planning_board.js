import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { _t } from "@web/core/l10n/translation";
import { deserializeDate, deserializeDateTime, serializeDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { assignLanes } from "../../views/timeline/timeline_utils";

const { DateTime } = luxon;

const PLANNING_MODEL = "medilab.planning.board";
const BOOKING_MODEL = "medilab.machine.booking";
const TEST_MODEL = "medilab.sample.test";
const FALLBACK_ACTION = "sol_laboratory.action_medilab_operations_board";
const REFRESH_MILLISECONDS = 60000;
const DAY_FIRST_HOUR = 7;
const DAY_LAST_HOUR = 19;
const LANE_HEIGHT = 30;
const NARROW_BAR_PIXELS = 160;
const SNAP_MINUTES = 15;
const RANGE_DAYS = { day: 1, three: 3, week: 7 };
const PRIORITY_TONES = { urgent: "danger", due_soon: "warning", normal: "muted" };
// The statuses of a booking that holds its machine; a test with such a booking is booked and cannot be dragged.
const HOLDING_STATUSES = ["scheduled", "in_progress"];
// Stages of a test that cannot be booked yet: locked outside the accreditation scope, or waiting for its sample.
const WAITING_STAGES = ["locked", "waiting_sample"];
// Stages of a test the plan found no slot for, or has not planned yet.
const UNBOOKED_STAGES = ["no_slot", "unplanned"];
// Groups of the queue folded at first, since nothing in them can be booked; a search opens them.
const FOLDED_GROUPS = ["waiting_sample", "locked"];
// The status a run's bar shows: the first of these that one of its bookings has.
const RUN_STATUSES = ["in_progress", "scheduled", "done"];
// Where the board keeps, for the browser tab's session, whether the timeline shows only the rows with work.
const BUSY_ONLY_KEY = "sol_laboratory.planning_board.busy_only";
const QUEUE_WIDTH_KEY = "sol_laboratory.planning_board.queue_width";
const DRAWER_WIDTH_KEY = "sol_laboratory.planning_board.drawer_width";
const MIN_QUEUE_WIDTH = 260;
const MAX_QUEUE_WIDTH = 640;
const MIN_DRAWER_WIDTH = 260;
const MAX_DRAWER_WIDTH = 560;
const MIN_TIMELINE_WIDTH = 320;

const OPEN_END = DateTime.fromISO("9999-12-31T00:00:00");

const parse = (value) => (value ? deserializeDateTime(value) : null);
// A duration rounded up to whole quarter hours, as the server books it.
const slotMinutes = (minutes) => Math.ceil((minutes || SNAP_MINUTES) / SNAP_MINUTES) * SNAP_MINUTES;

// Lower case without accents, so a search for "chi" finds "Chì".
function fold(text) {
  return (text || "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase();
}

export class PlanningBoard extends Component {
  static template = "sol_laboratory.PlanningBoard";
  props = useProps(standardActionServiceProps);

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.alive = true;
    // Only the answer to the latest read is shown, so a slower earlier one never replaces it.
    this.loading = new KeepLast();
    this.reloadOnClose = (closeParams) => (!closeParams?.noReload && this.alive ? this.load() : undefined);
    this.state = proxy({
      data: null,
      departmentId: false,
      offset: 0,
      range: "day",
      mode: "machines",
      filter: "all",
      query: "",
      selected: null,
      drag: null,
      hover: null,
      assigning: null,
      // Whether the person folded a group of the queue, by its key; a group they did not fold or open keeps its default.
      folded: {},
      assigned: null,
      busyOnly: browser.sessionStorage.getItem(BUSY_ONLY_KEY) !== "0",
      queueWidth: Number(browser.localStorage.getItem(QUEUE_WIDTH_KEY)) || null,
      drawerWidth: Number(browser.localStorage.getItem(DRAWER_WIDTH_KEY)) || null,
      legendOpen: false,
    });
    // Escape closes the panel on top, the Assign panel before the details, but not while a dialog is open over the
    // board, which takes the key itself, nor in a field, where it clears what was typed.
    useHotkey("escape", () => this.closeTopmost(), {
      isAvailable: (target) => Boolean(this.state.assigning || this.state.selected) && !target.closest?.("input, textarea, select"),
    });
    onWillStart(() => this.load());
    onMounted(() => {
      // A refresh that fails leaves the board as it was until the next one.
      this.refresh = setInterval(() => !this.state.drag && this.load().catch(() => {}), REFRESH_MILLISECONDS);
    });
    onWillUnmount(() => {
      this.alive = false;
      clearInterval(this.refresh);
    });
  }

  // Reads the board for the department, period and range chosen last. The day is counted from the company's today the
  // server gave, so the board's Today is the laboratory's, not the computer's.
  get bodyStyle() {
    const parts = [];
    if (this.state.queueWidth) {
      parts.push(`--o-plan-queue-w: ${this.state.queueWidth}px`);
    }
    if (this.state.drawerWidth) {
      parts.push(`--o-plan-drawer-w: ${this.state.drawerWidth}px`);
    }
    return parts.join("; ");
  }

  startPaneResize(ev, side) {
    if (ev.button !== 0) {
      return;
    }
    ev.preventDefault();
    const handle = ev.currentTarget;
    const body = handle.closest(".o_plan_body");
    if (!body) {
      return;
    }
    const total = body.getBoundingClientRect().width;
    const startX = ev.clientX;
    const startQueue = this.state.queueWidth || body.querySelector(".o_plan_queue")?.getBoundingClientRect().width || 380;
    const startDrawer =
      this.state.drawerWidth || body.querySelector(".o_plan_drawer")?.getBoundingClientRect().width || 384;
    const hasDrawer = Boolean(this.detail || this.state.assigning);
    handle.classList.add("is-resizing");
    handle.setPointerCapture?.(ev.pointerId);

    const onMove = (moveEv) => {
      const dx = moveEv.clientX - startX;
      if (side === "queue") {
        const other = hasDrawer ? startDrawer + 20 : 10;
        const max = Math.min(MAX_QUEUE_WIDTH, Math.max(MIN_QUEUE_WIDTH, total - other - MIN_TIMELINE_WIDTH));
        const next = Math.round(Math.min(max, Math.max(MIN_QUEUE_WIDTH, startQueue + dx)));
        this.state.queueWidth = next;
      } else {
        const max = Math.min(MAX_DRAWER_WIDTH, Math.max(MIN_DRAWER_WIDTH, total - startQueue - 20 - MIN_TIMELINE_WIDTH));
        const next = Math.round(Math.min(max, Math.max(MIN_DRAWER_WIDTH, startDrawer - dx)));
        this.state.drawerWidth = next;
      }
    };

    const onUp = (upEv) => {
      handle.classList.remove("is-resizing");
      handle.releasePointerCapture?.(upEv.pointerId);
      handle.removeEventListener("pointermove", onMove);
      handle.removeEventListener("pointerup", onUp);
      handle.removeEventListener("pointercancel", onUp);
      if (side === "queue" && this.state.queueWidth) {
        browser.localStorage.setItem(QUEUE_WIDTH_KEY, String(this.state.queueWidth));
      } else if (side === "drawer" && this.state.drawerWidth) {
        browser.localStorage.setItem(DRAWER_WIDTH_KEY, String(this.state.drawerWidth));
      }
    };

    handle.addEventListener("pointermove", onMove);
    handle.addEventListener("pointerup", onUp);
    handle.addEventListener("pointercancel", onUp);
  }

  resetPaneResize(side) {
    if (side === "queue") {
      this.state.queueWidth = null;
      browser.localStorage.removeItem(QUEUE_WIDTH_KEY);
    } else {
      this.state.drawerWidth = null;
      browser.localStorage.removeItem(DRAWER_WIDTH_KEY);
    }
  }

  async load() {
    if (!this.alive) {
      return;
    }
    const { departmentId, offset, range } = this.state;
    const today = this.data && deserializeDate(this.data.today);
    const data = await this.loading.add(
      this.orm.call(PLANNING_MODEL, "get_planning_data", [], {
        department_id: departmentId,
        start: offset && today ? today.plus({ days: offset }).toISODate() : false,
        days: RANGE_DAYS[range],
      })
    );
    if (!this.alive) {
      return;
    }
    if (!data.allowed) {
      await this.action.doAction(FALLBACK_ACTION, { stackPosition: "replaceCurrentAction" });
      return;
    }
    for (const item of [...data.bookings, ...data.others, ...data.late, ...data.queue, ...data.unrouted]) {
      this._hydrateItem(item);
    }
    for (const item of data.queue) {
      item.previousAt = parse(item.previous_start);
    }
    for (const machine of data.machines) {
      machine.downtimes = machine.downtimes.map((item) => ({ ...item, startAt: parse(item.start), endAt: parse(item.end) }));
    }
    for (const person of data.people) {
      person.overtimes = person.overtimes.map((item) => ({ ...item, startAt: parse(item.start), endAt: parse(item.end) }));
    }
    this.state.departmentId = data.department.id;
    this.state.data = data;
  }

  _hydrateItem(item) {
    item.startAt = parse(item.start);
    item.endAt = parse(item.end);
    item.dueAt = parse(item.due);
    // A measurement past its end holds the machine only when its tester or head asked for it: until the end they
    // gave, or open-ended when they gave none. Otherwise the machine is free at the end of its slot.
    const estimated = parse(item.estimated_end);
    // A measurement finished early frees its machine from when it finished.
    item.finishedAt = parse(item.finished);
    const freed = item.finishedAt && item.finishedAt < item.endAt ? item.finishedAt : item.endAt;
    item.holdAt = item.holds ? (estimated && estimated > item.endAt ? estimated : OPEN_END) : freed;
  }

  get data() {
    return this.state.data;
  }

  get now() {
    return parse(this.data.now);
  }

  // Period

  get rangeStart() {
    return deserializeDate(this.data.start);
  }

  // The period as loaded, which a step or a range chosen meanwhile replaces only once its answer arrives.
  get rangeLabel() {
    const start = this.rangeStart;
    const days = this.data.days;
    if (days === 1) {
      const date = start.toLocaleString({ weekday: "long", day: "numeric", month: "short" });
      return this.data.start === this.data.today ? _t("Today, %s", date) : date;
    }
    const end = start.plus({ days: days - 1 });
    return `${start.toLocaleString({ day: "numeric", month: "short" })} – ${end.toLocaleString({ day: "numeric", month: "short" })}`;
  }

  get canMove() {
    const days = RANGE_DAYS[this.state.range];
    return { back: this.state.offset > -this.data.history, forward: this.state.offset + days < this.data.horizon };
  }

  async setRange(range) {
    this.state.range = range;
    this.state.offset = Math.max(-this.data.history, Math.min(this.state.offset, this.data.horizon - RANGE_DAYS[range]));
    await this.load();
  }

  async move(step) {
    const days = RANGE_DAYS[this.state.range];
    this.state.offset = step === 0 ? 0 : Math.max(-this.data.history, Math.min(this.state.offset + step * days, this.data.horizon - days));
    await this.load();
  }

  async setDepartment(id) {
    Object.assign(this.state, { departmentId: Number(id), selected: null, assigning: null, assigned: null });
    await this.load();
  }

  // Queue

  get counts() {
    const queue = this.data.queue;
    return {
      all: queue.length,
      unassigned: queue.filter((test) => !test.tester_id).length,
      requests: queue.filter((test) => test.stage === "to_approve").length,
    };
  }

  // The filter in use: Requests shows only while there are requests, so deciding the last one shows them all again.
  get filter() {
    return this.state.filter === "requests" && !this.counts.requests ? "all" : this.state.filter;
  }

  get queue() {
    const words = fold(this.state.query).split(/\s+/).filter(Boolean);
    const filter = this.filter;
    return this.data.queue.filter((test) => {
      if (filter === "unassigned" && test.tester_id) {
        return false;
      }
      if (filter === "requests" && test.stage !== "to_approve") {
        return false;
      }
      const text = fold([test.code, test.parameter, test.method, test.machine, test.tester, test.suggested_tester].join(" "));
      return words.every((word) => text.includes(word));
    });
  }

  // The queue in groups by what the head does, each test in the first that fits: book what has no slot, act on a missed
  // start or a measurement past its end, then what to book, what is booked and what runs, and last what waits for its
  // sample or for the Lab Head to unlock it. A booked test waiting for a move the Lab Head decides stays booked.
  get queueGroups() {
    const groups = [
      { key: "unbooked", label: _t("Not booked yet"), tone: "warning", fits: (test) => UNBOOKED_STAGES.includes(test.stage) },
      { key: "missed", label: _t("Missed its start"), tone: "danger", fits: (test) => test.attention === "missed" },
      { key: "overrun", label: _t("Running past its end"), tone: "danger", fits: (test) => test.attention === "overrun" },
      { key: "to_book", label: _t("To book"), tone: "primary", fits: (test) => !HOLDING_STATUSES.includes(test.booking_status) && !WAITING_STAGES.includes(test.stage) },
      { key: "booked", label: _t("Booked"), tone: "success", fits: (test) => test.booking_status === "scheduled" },
      { key: "running", label: _t("Running"), tone: "info", fits: (test) => test.booking_status === "in_progress" },
      { key: "waiting_sample", label: _t("Waiting for the sample"), tone: "muted", fits: (test) => test.stage === "waiting_sample" },
      { key: "locked", label: _t("Locked: outside accreditation"), tone: "muted", fits: (test) => test.stage === "locked" },
    ];
    const placed = new Set();
    return groups
      .map((group) => {
        const tests = this.queue.filter((test) => !placed.has(test.id) && group.fits(test));
        tests.forEach((test) => placed.add(test.id));
        const folded = this.state.folded[group.key] ?? (FOLDED_GROUPS.includes(group.key) && !this.state.query.trim());
        return { ...group, tests, open: !folded };
      })
      .filter((group) => group.tests.length);
  }

  toggleGroup(group) {
    this.state.folded[group.key] = group.open;
  }

  stageLabel(test) {
    const slot = test.startAt ? this.span(test.startAt, test.endAt) : "";
    const where = test.machine ? ` · ${test.machine}` : "";
    switch (test.stage) {
      case "locked":
        return { tone: "danger", icon: "lock", text: _t("Locked: outside accreditation") };
      case "waiting_sample":
        return { tone: "muted", icon: "inventory_2", text: _t("Waiting for the sample") };
      case "unplanned":
        return { tone: "muted", icon: "hourglass_empty", text: _t("Not planned yet") };
      case "no_slot":
        // A test without a due date is fitted within the plan's horizon, so it can be without a slot too.
        return { tone: "danger", icon: "event_busy", text: test.dueAt ? _t("No slot before its due date") : _t("No free slot") };
      case "planned":
        return { tone: "primary", icon: "auto_awesome", text: _t("Plan: %s", slot + where) };
      case "pinned":
        return { tone: "primary", icon: "push_pin", text: _t("Pinned: %s", slot + where) };
      case "to_approve":
        if (test.move_request) {
          return { tone: "warning", icon: "approval", text: _t("Asks to move to %s", test.move_request) };
        }
        return { tone: "warning", icon: "approval", text: _t("To approve: %s", slot + where) };
      case "scheduled":
        return { tone: "primary", icon: "event_available", text: _t("Scheduled: %s", slot + where) };
      default:
        if (test.endAt && test.endAt <= this.now) {
          return { tone: "danger", icon: "timer_off", text: _t("Past its end since %s", this.dayTime(test.endAt)) };
        }
        return { tone: "info", icon: "play_circle", text: _t("Running until %s", test.endAt ? test.endAt.toFormat("HH:mm") : "") };
    }
  }

  // The one label of a test's line: its slot as machine and start, why it has none, the move it asks for or since when
  // it runs past its end. Its whole stage shows on hover and in its details. A slot keeps its start apart, so a long
  // machine code gives way before it.
  statusLabel(test) {
    const stage = this.stageLabel(test);
    const status = { ...stage, title: stage.text };
    if (test.attention === "overrun") {
      return { ...status, text: _t("Past its end since %s", this.shortTime(test.endAt)) };
    }
    if (!test.startAt || test.move_request) {
      return status;
    }
    const machine = test.machine_code || test.machine;
    const start = this.shortTime(test.startAt);
    const text = [machine, start].filter(Boolean).join(" · ");
    return { ...status, text, machine, start, tone: test.attention === "missed" ? "danger" : stage.tone };
  }

  // Why the test needs attention, when its stage does not say it already: a test without a slot reads so as its stage.
  attentionLabel(test) {
    const labels = {
      overrun: _t("Running past its end"),
      tester_not_free: _t("Its tester is not free in time; another tester is"),
      missed: _t("Its start was missed"),
      past_due: _t("Past its due date"),
      at_risk: _t("Planned to finish after its due date"),
    };
    return labels[test.attention] || "";
  }

  // What keeps a test without a slot in time from one.
  bottleneckLabel(test) {
    const labels = {
      no_usable_machine: _t("No usable machine"),
      tester_hours_full: _t("Testers' hours full"),
      machine_capacity_full: _t("Machine schedule full"),
      room_unavailable: _t("Room unavailable"),
    };
    return labels[test.bottleneck] || "";
  }

  wayOutLabel(way) {
    const labels = {
      book: _t("Book another machine or tester"),
      overtime: _t("Plan OverTime"),
      add_machine: _t("Add machine"),
      preempt: _t("Preempt lower-priority booking"),
      urgent: _t("Mark urgent"),
      due_date: _t("Change due date"),
      outsource: _t("Outsource"),
      return: _t("Return to plan"),
      push_back: _t("Push back the day"),
      keep: _t("Keep the machine until…"),
      reschedule: _t("Reschedule"),
    };
    return labels[way];
  }

  // When the test is due, always as a date or time, and how late when its due date passed.
  dueLabel(test) {
    if (!test.dueAt) {
      return { tone: "muted", text: _t("No due date"), title: "" };
    }
    const now = this.now;
    const title = test.dueAt.toLocaleString({ weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    const days = Math.round(test.dueAt.startOf("day").diff(now.startOf("day"), "days").days);
    if (test.dueAt < now) {
      const text = days < 0 ? _t("%s d late", -days) : _t("Late since %s", test.dueAt.toFormat("HH:mm"));
      return { tone: "danger", text, title };
    }
    if (days === 0) {
      return { tone: "warning", text: _t("Due today %s", test.dueAt.toFormat("HH:mm")), title };
    }
    if (days === 1) {
      return { tone: "warning", text: _t("Due tomorrow %s", test.dueAt.toFormat("HH:mm")), title };
    }
    let tone = "muted";
    if (test.priority === "due_soon") {
      tone = "warning";
    } else if (days <= 3) {
      tone = "primary";
    }
    return { tone, text: _t("Due %s", this.dayTime(test.dueAt)), title };
  }

  // How late a queued test is, or that it is due today or tomorrow; a later due date shows only in its details.
  lateLabel(test) {
    if (!test.dueAt) {
      return null;
    }
    const days = Math.round(test.dueAt.startOf("day").diff(this.now.startOf("day"), "days").days);
    return days <= 1 ? this.dueLabel(test) : null;
  }

  // At risk of missing its due date; a test already late reads as late instead.
  atRisk(test) {
    return test.at_risk && !(test.dueAt && test.dueAt < this.now);
  }

  priorityLabel(priority) {
    const labels = { urgent: _t("Urgent"), due_soon: _t("Due soon"), normal: _t("Normal") };
    return { text: labels[priority], tone: PRIORITY_TONES[priority] };
  }

  dayTime(moment) {
    const today = this.now.startOf("day");
    if (moment.hasSame(today, "day")) {
      return moment.toFormat("HH:mm");
    }
    if (moment.hasSame(today.plus({ days: 1 }), "day")) {
      return _t("tomorrow %s", moment.toFormat("HH:mm"));
    }
    return moment.toLocaleString({ weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  }

  // A moment as short as a queue line allows: the time today, else the time and its weekday within a week, else the
  // time and date.
  shortTime(moment) {
    const days = Math.abs(Math.round(moment.startOf("day").diff(this.now.startOf("day"), "days").days));
    const time = moment.toFormat("HH:mm");
    if (!days) {
      return time;
    }
    return `${time} ${days < 7 ? moment.toFormat("ccc") : moment.toLocaleString({ day: "numeric", month: "numeric" })}`;
  }

  span(start, end) {
    if (!start) {
      return "";
    }
    if (!end) {
      return this.dayTime(start);
    }
    return `${this.dayTime(start)} – ${end.hasSame(start, "day") ? end.toFormat("HH:mm") : this.dayTime(end)}`;
  }

  // Timeline

  get scale() {
    const days = this.data.days;
    const start = this.rangeStart;
    const end = start.plus({ days });
    const first = DAY_FIRST_HOUR;
    const width = DAY_LAST_HOUR - DAY_FIRST_HOUR;
    const hoursOf = (moment) => moment.diff(moment.startOf("day"), "hours").hours;
    const position = (moment) => {
      if (moment <= start) {
        return 0;
      }
      if (moment >= end) {
        return 100;
      }
      const index = Math.floor(moment.diff(start, "days").days);
      const within = Math.min(Math.max((hoursOf(moment) - first) / width, 0), 1);
      return ((index + within) / days) * 100;
    };
    // The moment at a share of the track, snapped to the quarter hour.
    const momentAt = (share) => {
      const clamped = Math.min(Math.max(share, 0), 0.9999) * days;
      const index = Math.floor(clamped);
      const minutes = Math.round(((clamped - index) * width * 60) / SNAP_MINUTES) * SNAP_MINUTES;
      return start.plus({ days: index, hours: first, minutes });
    };
    const step = { 1: 1, 3: 3, 7: 6 }[days];
    const ticks = [];
    const dayHeads = [];
    for (let index = 0; index < days; index++) {
      const day = start.plus({ days: index });
      dayHeads.push({
        key: day.toISODate(),
        label: day.toLocaleString({ weekday: "short", day: "numeric", month: "short" }),
        style: `left: ${(index / days) * 100}%; width: ${100 / days}%`,
        weekend: day.weekday > 5,
      });
      for (let hour = first; hour < DAY_LAST_HOUR; hour += step) {
        ticks.push({ key: `${index}-${hour}`, left: ((index + (hour - first) / width) / days) * 100, label: String(hour).padStart(2, "0"), major: hour === first && index > 0 });
      }
    }
    const now = this.now;
    // An hour keeps enough room to read a booking, and the timeline scrolls sideways instead of squeezing it.
    const hourPixels = { 1: 64, 3: 40, 7: 22 }[days];
    const trackPixels = days * width * hourPixels;
    const minWidth = `min-width: calc(var(--o-plan-name-width) + var(--o-plan-late-width) + ${trackPixels}px)`;
    // The share of the track a bar's minimum width of 3.25rem takes at least.
    const minBarShare = ((3.25 * 16 + 4) / trackPixels) * 100;
    const nowShown = now > start && now < end && hoursOf(now) >= first && hoursOf(now) <= DAY_LAST_HOUR;
    return {
      start,
      end,
      position,
      momentAt,
      ticks,
      minWidth,
      minBarShare,
      trackPixels,
      dayHeads: days > 1 ? dayHeads : [],
      now: nowShown ? position(now) : null,
    };
  }

  // The rows of the timeline, and the rows with no work in the period folded into one line while only the rows with
  // work are shown. A row that takes the test being dragged is shown, so a drop never needs a hidden row.
  get timeline() {
    const byMachine = this.state.mode === "machines";
    const late = byMachine ? this.lateChips : new Map();
    const all = this.allRows(late);
    const busyOnly = this.state.busyOnly;
    const rows = all.filter((row) => !busyOnly || row.busy || (this.state.drag && this.accepts(row.id)));
    const idle = all.filter((row) => !rows.includes(row));
    return {
      rows,
      empty: !all.length,
      late: rows.some((row) => row.late.length),
      idle: idle.length ? { label: this.idleLabel(idle.length), names: idle.map((row) => row.name).join(", ") } : null,
    };
  }

  idleLabel(count) {
    if (this.state.mode === "machines") {
      return count === 1 ? _t("1 idle machine") : _t("%s idle machines", count);
    }
    return count === 1 ? _t("1 idle tester") : _t("%s idle testers", count);
  }

  setBusyOnly(busyOnly) {
    this.state.busyOnly = busyOnly;
    browser.sessionStorage.setItem(BUSY_ONLY_KEY, busyOnly ? "1" : "0");
  }

  // Each machine's bookings that missed their start or run past their end, on any day, as chips at the start of its row.
  get lateChips() {
    const chips = new Map();
    const selectedTestId = this.selectedTestId;
    for (const booking of this.data.late) {
      const test = this.testOf(booking.test_id);
      const since = booking.overrun ? _t("Past its end since %s", this.dayTime(booking.endAt)) : _t("Missed its start at %s", this.dayTime(booking.startAt));
      // The Lab Head drags a missed booking onto its machine to reschedule it, as its details offer.
      const draggable = Boolean(this.data.is_lab_head && test?.ways_out.includes("reschedule"));
      if (!chips.has(booking.machine_id)) {
        chips.set(booking.machine_id, []);
      }
      chips.get(booking.machine_id).push({
        key: booking.id,
        id: booking.id,
        testId: booking.test_id,
        machineId: booking.machine_id,
        overrun: booking.overrun,
        draggable,
        label: booking.code.split(".").pop(),
        title: [`${booking.code} · ${booking.parameter}`, since, booking.person].filter(Boolean).join("\n"),
        selected: booking.test_id === selectedTestId,
      });
    }
    return chips;
  }

  allRows(late) {
    const scale = this.scale;
    const drag = this.state.drag;
    const selectedTestId = this.selectedTestId;
    const inWindow = (item) => item.startAt && (item.holdAt || item.endAt) && (item.holdAt || item.endAt) > scale.start && item.startAt < scale.end;
    const bookings = this.data.bookings.filter(inWindow);
    const byMachine = this.state.mode === "machines";
    const sources = byMachine ? this.data.machines : this.data.people;
    return sources.map((source) => {
      // Cancelled bookings come last, so the booking that took a cancelled one's slot keeps the first lane.
      const own = bookings
        .filter((booking) => (byMachine ? booking.machine_id : booking.person_id) === source.id)
        .sort((a, b) => (a.status === "cancelled") - (b.status === "cancelled"));
      // On a machine, the scheduled bookings of one run, sharing its method and interval, are one bar; a cancelled
      // booking stays apart from the run that took its slot.
      const groups = new Map();
      for (const booking of own) {
        const key = byMachine && booking.status !== "proposed" ? `${booking.method_id}|${booking.start}|${booking.end}|${booking.status === "cancelled"}` : `b${booking.id}`;
        if (!groups.has(key)) {
          groups.set(key, []);
        }
        groups.get(key).push(booking);
      }
      // A run holds its machine until the last of its bookings lets it go.
      const bars = [...groups.values()].map((items) => ({
        items,
        start: scale.position(items[0].startAt),
        end: scale.position(DateTime.max(...items.map((item) => item.holdAt))),
      }));
      if (byMachine) {
        for (const other of this.data.others.filter((item) => item.machine_id === source.id && inWindow(item))) {
          bars.push({ other, start: scale.position(other.startAt), end: scale.position(other.holdAt) });
        }
      }
      // A bar is drawn at least its minimum width, so lanes stack bars that would overlap at that width.
      const lanes = assignLanes(bars.map((bar) => Object.assign(bar, { end: Math.max(bar.end, bar.start + scale.minBarShare) })));
      const shades = (byMachine ? source.downtimes : source.overtimes)
        .filter(inWindow)
        .map((item, index) => {
          const left = scale.position(item.startAt);
          return {
            key: index,
            title: `${byMachine ? item.name : _t("OverTime: %s", item.reason)}\n${this.span(item.startAt, item.endAt)}`,
            style: `left: ${left}%; width: ${Math.max(scale.position(item.endAt) - left, 0.4)}%`,
          };
        });
      const unusable = byMachine ? this.unusableReason(source) : "";
      let dropState = "";
      let refusal = "";
      let hint = "";
      // While dragging, a row that cannot take the test says why. A machine out of use keeps its hatching and still
      // takes the drop, so Book Machine or the server gives its own answer. A missed booking is rescheduled on its own
      // machine, at the earliest slot free for it, which its row says.
      if (drag && !this.accepts(source.id)) {
        dropState = "o_plan_drop_no";
        if (!drag.late) {
          refusal = byMachine ? _t("Not linked to this method") : _t("Not authorized for this parameter");
        }
      } else if (drag?.late) {
        dropState = "o_plan_drop_ok";
        hint = _t("Drop to reschedule at the earliest free slot");
      } else if (drag) {
        dropState = unusable ? "" : "o_plan_drop_ok";
        refusal = unusable;
      }
      const hover = this.state.hover && this.state.hover.rowId === source.id ? this.state.hover : null;
      const bookingCount = own.length === 1 ? _t("1 booking") : _t("%s bookings", own.length);
      const lateChips = (byMachine && late.get(source.id)) || [];
      return {
        key: source.id,
        id: source.id,
        name: source.name,
        title: [source.name, byMachine ? [source.code, source.location].filter(Boolean).join(" · ") : bookingCount].filter(Boolean).join("\n"),
        busy: Boolean(own.length || bars.length || shades.length || lateChips.length),
        late: lateChips,
        unusable: Boolean(unusable),
        height: lanes * LANE_HEIGHT + 8,
        shades,
        shadeClass: byMachine ? "o_plan_down" : "o_plan_overtime",
        dropState,
        refusal,
        hint,
        hover,
        bars: bars.map((bar) => this.bar(bar, scale, selectedTestId)),
      };
    });
  }

  // Why the machine takes no booking now, from its status; empty when it is in use.
  unusableReason(machine) {
    return { under_repair: _t("Machine under repair"), retired: _t("Machine retired") }[machine.status] || "";
  }

  otherLabel(status) {
    return { done: _t("Done"), cancelled: _t("Cancelled") }[status] || _t("Booked");
  }

  // A bar too short for the whole sample code starts with its last part, so the truncated label still tells it apart.
  // keptUntil is when the last of the bar's measurements past their end lets the machine go, or null.
  barLabel(items, narrow, keptUntil) {
    const booking = items[0];
    const code = narrow ? booking.code.split(".").pop() : booking.code;
    let label = this.state.mode === "machines" ? `${code} · ${booking.parameter}` : `${code} · ${booking.machine || booking.method}`;
    if (items.length > 1 || (this.state.mode === "machines" && booking.capacity > 1)) {
      const samples = new Set(items.map((item) => item.sample_id)).size;
      label = _t("%(method)s · %(samples)s/%(capacity)s", { method: booking.method, samples, capacity: booking.capacity });
    }
    if (!keptUntil) {
      return label;
    }
    return +keptUntil === +OPEN_END ? _t("Kept until it ends · %s", label) : _t("Kept until %(end)s · %(label)s", { end: this.dayTime(keptUntil), label });
  }

  bar(bar, scale, selectedTestId) {
    const style = `left: ${bar.start}%; width: ${Math.max(bar.end - bar.start, 0.6)}%; top: ${bar.lane * LANE_HEIGHT + 4}px`;
    if (bar.other) {
      return { key: `o${bar.other.id}`, own: false, label: bar.other.holds ? _t("Other department, kept past its end") : this.otherLabel(bar.other.status), title: [this.span(bar.other.startAt, bar.other.endAt), bar.other.department].join("\n"), style };
    }
    // A run's bar says what the whole run does: running while one of its measurements runs, pinned when one is.
    const items = bar.items;
    const booking = items[0];
    const status = RUN_STATUSES.find((value) => items.some((item) => item.status === value)) || booking.status;
    const holding = items.filter((item) => item.holds);
    const keptUntil = holding.length ? DateTime.max(...holding.map((item) => item.holdAt)) : null;
    let tone = `o_plan_bar_${status}`;
    if (items.some((item) => item.overrun || item.at_risk)) {
      tone += " o_plan_bar_danger";
    } else if (items.some((item) => item.priority === "urgent")) {
      tone += " o_plan_bar_urgent";
    }
    if (items.some((item) => item.pinned)) {
      tone += " o_plan_bar_pinned";
    }
    if (keptUntil) {
      tone += " o_plan_bar_overrun";
    }
    const who = (item) => (item.held ? _t("%s (held by the plan)", item.person) : item.person);
    const narrow = ((bar.end - bar.start) / 100) * scale.trackPixels < NARROW_BAR_PIXELS;
    // The Lab Head moves a scheduled booking, or a whole run, that has not started to an earlier start on its machines.
    const pullable =
      this.data.is_lab_head && this.state.mode === "machines" && items.every((item) => item.status === "scheduled") && booking.startAt > this.now;
    return {
      key: `b${booking.id}`,
      own: true,
      id: booking.id,
      testId: booking.test_id,
      bookingIds: items.map((item) => item.id),
      pullable,
      draggable: status === "proposed" || pullable,
      label: this.barLabel(items, narrow, keptUntil),
      title: [
        this.span(booking.startAt, booking.endAt),
        booking.method,
        booking.machine,
        status !== "proposed" ? _t("Booked by %s", booking.booked_by || _t("the plan")) : "",
        booking.finishedAt ? _t("Finished at %s", this.dayTime(booking.finishedAt)) : "",
        ...items.map((item) => [`${item.code} · ${item.parameter}`, who(item)].filter(Boolean).join(" · ")),
      ]
        .filter(Boolean)
        .join("\n"),
      tone: tone + (items.some((item) => item.test_id === selectedTestId) ? " o_plan_selected" : ""),
      style,
    };
  }

  // Dragging

  testOf(testId) {
    return this.data.queue.find((test) => test.id === testId);
  }

  // Only a test whose booking the plan proposes is dragged; a scheduled one moves through a plan revision.
  canDrag(test) {
    return test.booking_status === "proposed";
  }

  // Whether the row takes the dragged test: a machine linked to its method, or a tester authorized for its parameter.
  accepts(rowId) {
    const late = this.state.drag?.late;
    if (late) {
      return this.state.mode === "machines" && rowId === late.machineId;
    }
    const run = this.state.drag && this.state.drag.run;
    if (run) {
      return this.state.mode === "machines" && String(rowId) in run.minutesByMachine;
    }
    const test = this.state.drag && this.testOf(this.state.drag.testId);
    if (!test) {
      return false;
    }
    if (this.state.mode === "machines") {
      return test.machine_ids.includes(rowId);
    }
    return test.authorized.some((person) => person.id === rowId);
  }

  onDragStart(event, testId) {
    const test = this.testOf(testId);
    if (!test || !this.canDrag(test)) {
      event.preventDefault();
      return;
    }
    this.startDragging(event, String(testId), `${test.code} · ${test.parameter}`);
    this.state.drag = { testId };
  }

  startDragging(event, data, label) {
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", data);
    // A small chip follows the pointer instead of a faded copy of the card, so the rows stay readable.
    const chip = document.createElement("div");
    chip.className = "o_plan_drag_chip";
    chip.textContent = label;
    document.body.appendChild(chip);
    event.dataTransfer.setDragImage(chip, 12, 14);
    setTimeout(() => chip.remove());
  }

  // The Lab Head drags a scheduled bar: its booking, or every booking of its run, moves together.
  onPullStart(event, bar) {
    const items = this.data.bookings.filter((item) => bar.bookingIds.includes(item.id));
    const first = items[0];
    this.startDragging(event, bar.bookingIds.join(","), bar.label);
    // The server's verdict on each slot the run was dragged over, so a slot is checked once.
    this.verdicts = new Map();
    this.state.drag = {
      run: { bookingIds: bar.bookingIds, methodId: first.method_id, minutesByMachine: first.minutes_by_machine },
    };
  }

  onLateDragStart(event, chip) {
    if (!chip.draggable) {
      event.preventDefault();
      return;
    }
    this.startDragging(event, String(chip.id), chip.title.split("\n")[0]);
    this.state.drag = { late: { testId: chip.testId, machineId: chip.machineId } };
  }

  onDragEnd() {
    this.state.drag = null;
    this.state.hover = null;
  }

  shareOf(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    return (event.clientX - rect.left) / rect.width;
  }

  // How long the test takes on the row: on a machine, by the machine's link to its method; on a tester, as planned.
  minutesOn(test, rowId) {
    return slotMinutes(this.state.mode === "machines" ? test.minutes_by_machine[String(rowId)] || test.minutes : test.minutes);
  }

  // The run of the test's method on the machine that is not started, has a place for its sample and covers the moment.
  runAt(test, rowId, moment) {
    if (this.state.mode !== "machines") {
      return null;
    }
    const runs = new Map();
    for (const booking of this.data.bookings) {
      if (booking.machine_id !== rowId || booking.method_id !== test.method_id || booking.test_id === test.id || !booking.startAt || booking.startAt <= this.now) {
        continue;
      }
      if (booking.status !== "scheduled" && booking.status !== "proposed") {
        continue;
      }
      const key = `${booking.start}|${booking.end}`;
      if (!runs.has(key)) {
        runs.set(key, { startAt: booking.startAt, endAt: booking.endAt, capacity: booking.capacity, samples: new Set() });
      }
      runs.get(key).samples.add(booking.sample_id);
    }
    for (const run of runs.values()) {
      const hasPlace = run.samples.has(test.sample_id) || run.samples.size < run.capacity;
      if (hasPlace && moment >= run.startAt.minus({ minutes: SNAP_MINUTES }) && moment < run.endAt) {
        return run;
      }
    }
    return null;
  }

  // What dropping the test on the row at the moment would give, worked out on the board; Book Machine checks it again.
  preview(test, row, moment) {
    const run = this.runAt(test, row.id, moment);
    let start = run ? run.startAt : moment;
    if (start < this.now) {
      start = this.now.plus({ minutes: SNAP_MINUTES - (this.now.minute % SNAP_MINUTES) }).startOf("minute");
    }
    const end = start.plus({ minutes: this.minutesOn(test, row.id) });
    const overlaps = (item) => item.startAt && (item.holdAt || item.endAt) && item.startAt < end && (item.holdAt || item.endAt) > start;
    const heldBy = (item) => item.holds && overlaps(item);
    const byMachine = this.state.mode === "machines";
    const reserves = (item) => HOLDING_STATUSES.includes(item.status) && overlaps(item);
    const busy = this.data.bookings.some((booking) => booking.test_id !== test.id && (byMachine ? booking.machine_id : booking.person_id) === row.id && reserves(booking));
    const other = byMachine && this.data.others.some((item) => item.machine_id === row.id && reserves(item));
    const machine = byMachine && this.data.machines.find((item) => item.id === row.id);
    const down = machine && machine.downtimes.some(overlaps);
    const unusable = machine && this.unusableReason(machine);
    const holdsRow = (item) => item.machine_id === row.id && heldBy(item);
    const held = byMachine && (this.data.bookings.some(holdsRow) || this.data.others.some(holdsRow));
    const late = test.dueAt && end > test.dueAt;
    const [tone, verdict] = this.slotVerdict({ unusable, run, down, held, taken: busy || other, byMachine, late });
    return { start, end, tone, verdict, time: `${start.toFormat("ccc HH:mm")} – ${end.toFormat("HH:mm")}` };
  }

  // The tone and the words of a slot's preview, the first reason that applies.
  slotVerdict({ unusable, run, down, held, taken, byMachine, late }) {
    if (unusable) {
      return ["bad", unusable];
    }
    if (run) {
      return ["ok", _t("Joins the run: %(samples)s of %(capacity)s samples", { samples: run.samples.size + 1, capacity: run.capacity })];
    }
    if (down) {
      return ["bad", _t("Machine in maintenance")];
    }
    if (held) {
      return ["bad", _t("Machine held by a measurement past its end")];
    }
    if (taken) {
      return ["bad", byMachine ? _t("Machine already booked") : _t("Tester already booked")];
    }
    if (late) {
      return ["warn", _t("Ends after its due date")];
    }
    return ["ok", _t("Free")];
  }

  // Where a dragged run would start over the moment: at the start of a run of its method it can join there, otherwise at
  // the moment, never before now.
  pullStart(run, row, moment) {
    const joined = this.data.bookings.find(
      (item) =>
        item.machine_id === row.id &&
        item.method_id === run.methodId &&
        item.status === "scheduled" &&
        !run.bookingIds.includes(item.id) &&
        item.startAt > this.now &&
        moment >= item.startAt.minus({ minutes: SNAP_MINUTES }) &&
        moment < item.endAt
    );
    const start = joined ? joined.startAt : moment;
    if (start < this.now) {
      return this.now.plus({ minutes: SNAP_MINUTES - (this.now.minute % SNAP_MINUTES) }).startOf("minute");
    }
    return start;
  }

  // Over a machine, the block the run would take there and the server's verdict on it: free, joining a run, or why not.
  onPullOver(event, row) {
    const run = this.state.drag.run;
    if (!this.accepts(row.id)) {
      return;
    }
    event.preventDefault();
    const moment = this.scale.momentAt(this.shareOf(event));
    const hover = this.state.hover;
    if (hover && hover.rowId === row.id && +hover.moment === +moment) {
      return;
    }
    const start = this.pullStart(run, row, moment);
    const end = start.plus({ minutes: slotMinutes(run.minutesByMachine[String(row.id)]) });
    const left = this.scale.position(start);
    const key = `${row.id}|${+start}`;
    const known = this.verdicts.get(key);
    this.state.hover = {
      rowId: row.id,
      moment,
      start,
      key,
      style: `left: ${left}%; width: ${Math.max(this.scale.position(end) - left, 0.8)}%`,
      flip: left > 70,
      time: `${start.toFormat("ccc HH:mm")} – ${end.toFormat("HH:mm")}`,
      tone: known ? known.tone : "wait",
      verdict: known ? known.verdict : _t("Checking…"),
    };
    if (!this.verdicts.has(key)) {
      // A failed check is forgotten, so hovering the slot again asks again.
      this.checkPull(key, run.bookingIds, row.id, start).catch(() => this.verdicts.delete(key));
    }
  }

  async checkPull(key, bookingIds, machineId, start) {
    this.verdicts.set(key, null);
    const result = await this.orm.silent.call(BOOKING_MODEL, "preview_pull_run", [bookingIds, machineId, serializeDateTime(start)]);
    this.verdicts.set(key, result);
    const hover = this.state.hover;
    if (hover && hover.key === key) {
      Object.assign(hover, result);
    }
  }

  onDragOver(event, row) {
    if (this.state.drag && this.state.drag.run) {
      this.onPullOver(event, row);
      return;
    }
    if (this.state.drag?.late) {
      if (this.accepts(row.id)) {
        event.preventDefault();
      }
      return;
    }
    const test = this.state.drag && this.testOf(this.state.drag.testId);
    if (!test || !this.accepts(row.id)) {
      return;
    }
    event.preventDefault();
    const moment = this.scale.momentAt(this.shareOf(event));
    const hover = this.state.hover;
    if (hover && hover.rowId === row.id && +hover.moment === +moment) {
      return;
    }
    const preview = this.preview(test, row, moment);
    const left = this.scale.position(preview.start);
    this.state.hover = {
      rowId: row.id,
      moment,
      start: preview.start,
      style: `left: ${left}%; width: ${Math.max(this.scale.position(preview.end) - left, 0.8)}%`,
      flip: left > 70,
      ...preview,
    };
  }

  onDragLeave(event, row) {
    if (this.state.hover && this.state.hover.rowId === row.id && !event.currentTarget.contains(event.relatedTarget)) {
      this.state.hover = null;
    }
  }

  async onDrop(event, row) {
    const drag = this.state.drag;
    const hover = this.state.hover;
    const accepted = Boolean(drag) && this.accepts(row.id);
    this.onDragEnd();
    if (!accepted) {
      return;
    }
    event.preventDefault();
    if (drag.late) {
      await this.wayOut({ id: drag.late.testId }, "reschedule");
      return;
    }
    if (drag.run) {
      const start = hover && hover.rowId === row.id ? hover.start : this.pullStart(drag.run, row, this.scale.momentAt(this.shareOf(event)));
      await this.pull(drag.run.bookingIds, row.id, start);
      return;
    }
    const test = this.testOf(drag.testId);
    const start = hover && hover.rowId === row.id ? hover.start : this.preview(test, row, this.scale.momentAt(this.shareOf(event))).start;
    const byMachine = this.state.mode === "machines";
    await this.book(test.booking_id, {
      machine_id: byMachine ? row.id : false,
      person_id: byMachine ? false : row.id,
      start: serializeDateTime(start),
    });
  }

  // Actions

  // Runs a change and reads the board again: when the dialog it opens closes, otherwise at once, also when the server
  // refused it, so the board never shows what was there before.
  async run(call) {
    let reload = true;
    try {
      const action = await call();
      if (action && action.type) {
        // A notice that asks to restore the screen would open the board anew, on its first department and day; the
        // board reads itself again instead.
        const shown = action.tag === "display_notification" ? { ...action, params: { ...action.params, next: undefined } } : action;
        await this.action.doAction(shown, { onClose: this.reloadOnClose });
        reload = action.target !== "new";
      }
    } finally {
      if (reload) {
        await this.load();
      }
    }
  }

  book(bookingId, slot = {}) {
    return this.run(() => this.orm.call(PLANNING_MODEL, "action_book_slot", [bookingId], slot));
  }

  // The server checks the slot again and moves every booking of the run, or none.
  pull(bookingIds, machineId, start) {
    return this.run(() => this.orm.call(BOOKING_MODEL, "action_pull_run", [bookingIds, machineId, serializeDateTime(start)]));
  }

  wayOut(test, way) {
    return this.run(() => this.orm.call(PLANNING_MODEL, "action_way_out", [test.id, way]));
  }

  planOvertime(personId = null) {
    return this.run(() => this.orm.call(PLANNING_MODEL, "action_plan_overtime", personId ? [personId] : []));
  }

  approve(bookingId, method = "action_approve") {
    return this.run(() => this.orm.call(BOOKING_MODEL, method, [[bookingId]]));
  }

  returnToPlan(bookingId) {
    return this.run(() => this.orm.call(BOOKING_MODEL, "action_return_to_plan", [[bookingId]]));
  }

  preempt(bookingId) {
    return this.run(() => this.orm.call(BOOKING_MODEL, "action_preempt", [[bookingId]]));
  }

  stamp(value) {
    return value ? this.dayTime(parse(value)) : "";
  }

  suggestedLabel(test) {
    return _t("Suggested: %s", test.suggested_tester);
  }

  // The unassigned tests the plan suggests a tester for, with the slot that tester would get.
  get suggestions() {
    return this.data.queue.filter((test) => !test.tester_id && test.suggested_tester_id && !WAITING_STAGES.includes(test.stage));
  }

  get assignSuggestedLabel() {
    return _t("Assign suggested (%s)", this.suggestions.length);
  }

  get assignedLabel() {
    return _t("%s assigned.", this.state.assigned.assigned.length);
  }

  get queueLimitLabel() {
    return _t("Only the first %s tests are listed.", this.data.queue_limit);
  }

  // The Assign panel and the details share the drawer's place, so opening one closes the other.
  openAssigning(tests) {
    Object.assign(this.state, { assigned: null, selected: null, assigning: { rows: tests.map((test) => ({ test, chosen: true })) } });
  }

  confirmAssigning() {
    const suggestions = {};
    for (const row of this.state.assigning.rows.filter((item) => item.chosen)) {
      suggestions[row.test.id] = row.test.suggested_tester_id;
    }
    return this.run(async () => {
      const result = await this.orm.call(PLANNING_MODEL, "action_assign_suggested", [this.data.department.id, suggestions]);
      Object.assign(this.state, { assigning: null, assigned: result });
    });
  }

  routeTest(test) {
    return this.run(() => this.orm.call(PLANNING_MODEL, "action_route_test", [test.id]));
  }

  // Approving tells when the plan changed meanwhile and the revision was worked out again for approval.
  decideRequest(request, approve) {
    return this.run(() => this.orm.call("medilab.plan.revision", approve ? "action_approve" : "action_reject", [[request.id]]));
  }

  closeTopmost() {
    if (this.state.assigning) {
      this.state.assigning = null;
    } else {
      this.state.selected = null;
    }
  }

  async openRecord(model, id) {
    await this.action.doAction({ type: "ir.actions.act_window", res_model: model, res_id: id, views: [[false, "form"]] }, { onClose: this.reloadOnClose });
  }

  // Details

  select(kind, id) {
    Object.assign(this.state, { assigning: null, selected: this.isSelected(kind, id) ? null : { kind, id } });
  }

  // A booking of the period, or a late one listed on its machine's row.
  bookingOf(id) {
    return this.data.bookings.find((item) => item.id === id) || this.data.late.find((item) => item.id === id);
  }

  isSelected(kind, id) {
    const selected = this.state.selected;
    return Boolean(selected && selected.kind === kind && selected.id === id);
  }

  // The test whose card and bars are highlighted, whether its card or one of its bars was selected.
  get selectedTestId() {
    const selected = this.state.selected;
    if (!selected || selected.kind === "test") {
      return selected?.id;
    }
    const booking = this.bookingOf(selected.id);
    return booking ? booking.test_id : null;
  }

  get detail() {
    const selected = this.state.selected;
    if (!selected) {
      return null;
    }
    let test;
    if (selected.kind === "booking") {
      const booking = this.bookingOf(selected.id);
      test = booking && this.testOf(booking.test_id);
      if (!test && booking) {
        return this.bookingOnlyDetail(booking);
      }
    } else {
      test = this.testOf(selected.id);
    }
    return test ? this.testDetail(test) : null;
  }

  testDetail(test) {
    const stage = this.stageLabel(test);
    const tester = test.tester || (test.suggested_tester ? _t("%s, suggested by the plan", test.suggested_tester) : _t("Unassigned"));
    const actions = [];
    const notStarted = test.booking_status === "scheduled" && test.startAt && test.startAt > this.now;
    if (!test.tester_id && test.suggested_tester_id && !WAITING_STAGES.includes(test.stage)) {
      actions.push({ key: "assign", label: _t("Assign %s", test.suggested_tester), icon: "person_add", primary: true, run: () => this.openAssigning([test]) });
    }
    if (test.can_decide_move) {
      actions.push(
        { key: "approve", label: _t("Approve move"), icon: "check", tone: "success", run: () => this.approve(test.booking_id, "action_approve_move") },
        { key: "refuse", label: _t("Refuse move"), icon: "close", tone: "danger", run: () => this.approve(test.booking_id, "action_refuse_move") }
      );
    } else if (test.stage === "to_approve") {
      actions.push({ key: "approve", label: _t("Approve request"), icon: "check", tone: "success", run: () => this.approve(test.booking_id) });
    }
    // A scheduled booking moves through a plan revision, so only a proposed one is booked or returned from here. A way
    // out that does the same is offered once, among the ways out.
    if (test.booking_status === "proposed" && !test.ways_out.includes("book")) {
      actions.push({ key: "book", label: test.tester_id ? _t("Book Machine") : _t("Assign and book"), icon: "event_available", primary: test.stage !== "to_approve", run: () => this.book(test.booking_id) });
    }
    if (test.booking_status === "proposed" && test.pinned && !test.ways_out.includes("return")) {
      actions.push({ key: "return", label: _t("Return to plan"), icon: "undo", run: () => this.returnToPlan(test.booking_id) });
    }
    if (notStarted && this.data.can_preempt) {
      actions.push({ key: "preempt", label: _t("Preempt booking"), icon: "event_busy", tone: "danger", run: () => this.preempt(test.booking_id) });
    }
    // The records behind the test open from quiet links under the actions.
    const links = [{ key: "test", label: _t("Open test"), run: () => this.openRecord(TEST_MODEL, test.id) }];
    if (test.booking_id) {
      links.push({ key: "booking", label: _t("Open booking"), run: () => this.openRecord(BOOKING_MODEL, test.booking_id) });
    }
    return {
      title: test.code,
      subtitle: test.parameter,
      stage,
      priority: this.priorityLabel(test.priority),
      atRisk: this.atRisk(test),
      facts: [
        { key: "due", label: _t("Due"), value: test.dueAt ? this.dayTime(test.dueAt) : _t("No due date") },
        { key: "return", label: _t("Expected return date"), value: test.expected_return ? deserializeDate(test.expected_return).toLocaleString({ day: "numeric", month: "short" }) : "" },
        { key: "reason", label: _t("Why urgent"), value: test.urgent_reason },
        { key: "tester", label: _t("Tester"), value: tester },
        { key: "method", label: _t("Method"), value: test.method },
        { key: "machine", label: _t("Machine"), value: test.machine },
        { key: "slot", label: _t("Slot"), value: test.startAt ? this.span(test.startAt, test.endAt) : "" },
        { key: "booked_by", label: _t("Booked by"), value: test.booking_status === "scheduled" ? test.booked_by || _t("The plan") : "" },
        { key: "moved", label: _t("Moved from"), value: test.previousAt ? this.dayTime(test.previousAt) : "" },
        { key: "move_request", label: _t("Asks to move to"), value: test.move_request },
        { key: "move_reason", label: _t("Reason to move"), value: test.move_reason },
        { key: "move_late", label: _t("Risk"), value: test.move_ends_late ? _t("The requested slot ends after the due date") : "" },
        { key: "move_refused", label: _t("Move refused"), value: test.move_refusal_reason },
        { key: "refusal", label: _t("Waiting"), value: test.refusal },
      ].filter((fact) => fact.value),
      needsAttention: Boolean(test.attention),
      attention: this.attentionLabel(test),
      bottleneck: this.bottleneckLabel(test),
      ways: test.ways_out.map((way) => ({ key: way, label: this.wayOutLabel(way), run: () => this.wayOut(test, way) })),
      actions,
      links,
    };
  }

  bookingOnlyDetail(booking) {
    return {
      title: booking.code,
      subtitle: booking.parameter,
      stage: {
        tone: { done: "muted", cancelled: "danger" }[booking.status] || "primary",
        icon: { done: "task_alt", cancelled: "event_busy" }[booking.status] || "event_available",
        text: this.bookingStageText(booking),
      },
      priority: this.priorityLabel(booking.priority),
      atRisk: booking.at_risk,
      facts: [
        { key: "machine", label: _t("Machine"), value: booking.machine },
        { key: "tester", label: _t("Tester"), value: booking.person },
        { key: "booked_by", label: _t("Booked by"), value: booking.booked_by || _t("The plan") },
      ].filter((fact) => fact.value),
      needsAttention: false,
      attention: "",
      ways: [],
      actions: [],
      links: [{ key: "booking", label: _t("Open booking"), run: () => this.openRecord(BOOKING_MODEL, booking.id) }],
    };
  }

  bookingStageText(booking) {
    const slot = this.span(booking.startAt, booking.endAt);
    if (booking.status === "done") {
      return _t("Done: %s", slot);
    }
    return booking.status === "cancelled" ? _t("Cancelled: %s", slot) : _t("Booked: %s", slot);
  }
}

registry.category("actions").add("sol_laboratory.planning_board", PlanningBoard);
