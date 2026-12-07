import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { deserializeDate, deserializeDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { assignLanes } from "../../views/timeline/timeline_utils";

const { DateTime } = luxon;

const BOARD_MODEL = "medilab.operations.board";
const BOOKING_MODEL = "medilab.machine.booking";
const TEST_MODEL = "medilab.sample.test";
const MY_TASKS_ACTION = "sol_laboratory.action_medilab_task_mine";
const QUEUE_ACTION = "sol_laboratory.action_medilab_task_queue";
// Each list keeps only what still waits, so going back to it after approving or rejecting one leaves that one out.
const APPROVALS = {
  results: { model: "medilab.test.result", waiting: [["status", "=", "requested"]] },
  versions: { model: "medilab.laboratory.file.version", waiting: [["approval_state", "in", ["none", "requested"]]] },
  bookings: {
    model: "medilab.machine.booking",
    waiting: ["|", ["status", "=", "proposed"], "&", ["status", "=", "scheduled"], ["requested_start", "!=", false]],
  },
};
const REFRESH_MILLISECONDS = 60000;
const CLOCK_MILLISECONDS = 30000;
const DAY_FIRST_HOUR = 7;
const DAY_LAST_HOUR = 19;
const LANE_HEIGHT = 28;
const LOOKAHEAD_DAYS = 7;
const DUE_SHOWN = 3;
const RANGE_DAYS = { day: 1, three: 3, week: 7 };
const UNAVAILABLE = ["maintenance", "calibration_overdue", "under_repair", "retired"];
const MACHINE_STATES = {
  available: ["available"],
  busy: ["busy", "overrun"],
  overrun: ["overrun"],
  unavailable: UNAVAILABLE,
};

const parse = (value) => (value ? deserializeDateTime(value) : null);

// Lower case without accents, so a search for "chi" finds "Chì".
function fold(text) {
  return (text || "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase();
}

export class OperationsBoard extends Component {
  static template = "sol_laboratory.OperationsBoard";
  props = useProps(standardActionServiceProps);

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.alive = true;
    this.reloadOnClose = (closeParams) => (!closeParams?.noReload && this.alive ? this.load() : undefined);
    this.state = proxy({
      data: null,
      now: DateTime.local(),
      query: "",
      flags: {},
      department: "",
      tester: "",
      machineFilter: null,
      range: "day",
      offset: 0,
      view: "machines",
      sort: "pressing",
      selected: null,
      openMethod: null,
      openDay: null,
    });
    this.onKeydown = (event) => {
      if (event.key === "Escape" && this.state.selected) {
        this.state.selected = null;
      }
    };
    onWillStart(() => this.load());
    onMounted(() => {
      this.clock = setInterval(() => (this.state.now = DateTime.local()), CLOCK_MILLISECONDS);
      this.refresh = setInterval(() => this.load(), REFRESH_MILLISECONDS);
      document.addEventListener("keydown", this.onKeydown);
    });
    onWillUnmount(() => {
      this.alive = false;
      clearInterval(this.clock);
      clearInterval(this.refresh);
      document.removeEventListener("keydown", this.onKeydown);
    });
  }

  async load() {
    if (!this.alive) {
      return;
    }
    const data = await this.orm.call(BOARD_MODEL, "get_board_data", []);
    if (!this.alive) {
      return;
    }
    if (!data.scope) {
      await this.action.doAction(MY_TASKS_ACTION, { stackPosition: "replaceCurrentAction" });
      return;
    }
    for (const booking of [...data.bookings, ...data.timeline]) {
      booking.startAt = parse(booking.start);
      booking.endAt = parse(booking.end);
      booking.dueAt = parse(booking.due);
      booking.expectedAt = parse(booking.estimated_end);
    }
    for (const test of data.tests) {
      test.dueAt = parse(test.due);
      test.bookedAt = parse(test.booking_start);
      test.bookedUntil = parse(test.booking_end);
    }
    for (const machine of data.machines) {
      machine.downtimes = machine.downtimes.map((downtime) => ({
        ...downtime,
        startAt: parse(downtime.start),
        endAt: parse(downtime.end),
      }));
    }
    if (this.state.machineFilter === null) {
      this.state.machineFilter = data.scope === "personal" && data.machines.some((machine) => machine.used) ? "mine" : "all";
    }
    this.state.data = data;
    this.state.now = DateTime.local();
  }

  get data() {
    return this.state.data;
  }

  get personal() {
    return this.data.scope === "personal";
  }

  get title() {
    if (this.personal) {
      return _t("Your day at the bench");
    }
    if (this.data.scope === "department") {
      return _t("%s today", this.data.department);
    }
    return _t("The laboratory today");
  }

  get dateLabel() {
    return this.state.now.toLocaleString({ weekday: "long", day: "numeric", month: "long" });
  }

  get clockLabel() {
    return this.state.now.toFormat("HH:mm");
  }

  // Filters

  get filtering() {
    const state = this.state;
    return Boolean(state.query.trim() || Object.values(state.flags).some(Boolean) || state.tester);
  }

  matchesText(values) {
    const words = fold(this.state.query).split(/\s+/).filter(Boolean);
    if (!words.length) {
      return true;
    }
    const text = fold(values.filter(Boolean).join(" "));
    return words.every((word) => text.includes(word));
  }

  bookingMatches(booking) {
    const { flags, department, tester } = this.state;
    if (department && booking.department !== department) {
      return false;
    }
    if (!booking.own) {
      return !this.filtering;
    }
    const now = this.state.now;
    const failed =
      (tester && booking.person !== tester) ||
      (flags.urgent && booking.priority !== "urgent") ||
      (flags.risk && !booking.at_risk) ||
      (flags.late && !(booking.dueAt && booking.dueAt < now)) ||
      (flags.running && booking.status !== "in_progress") ||
      (flags.overrun && !booking.overrun) ||
      (flags.missed && !booking.missed);
    return !failed && this.matchesText([booking.code, booking.parameter, booking.method, booking.machine, booking.person, booking.department]);
  }

  testMatches(test) {
    const { flags, department, tester } = this.state;
    const now = this.state.now;
    const failed =
      (department && test.department !== department) ||
      (tester && test.person !== tester) ||
      (flags.urgent && test.priority !== "urgent") ||
      (flags.risk && !test.at_risk) ||
      (flags.late && !(test.dueAt && test.dueAt < now)) ||
      ((flags.running || flags.overrun) && test.booking_status !== "in_progress") ||
      flags.missed;
    return !failed && this.matchesText([test.code, test.parameter, test.method, test.machine, test.person, test.department, test.urgent_reason]);
  }

  toggleFlag(key) {
    this.state.flags[key] = !this.state.flags[key];
  }

  clearFilters() {
    Object.assign(this.state, { query: "", flags: {}, department: "", tester: "" });
  }

  get departmentOptions() {
    const names = new Set([
      ...this.data.machines.map((machine) => machine.department),
      ...this.data.tests.map((test) => test.department),
      ...this.data.bookings.map((booking) => booking.department),
    ]);
    names.delete("");
    return [...names].sort((a, b) => a.localeCompare(b));
  }

  get testerOptions() {
    const names = new Set([...this.data.bookings.map((booking) => booking.person), ...this.data.tests.map((test) => test.person)]);
    names.delete("");
    return [...names].sort((a, b) => a.localeCompare(b));
  }

  // The figures beside the title, each a filter of the board; a zero is left out.
  get chips() {
    const now = this.state.now;
    const bookings = this.data.bookings;
    const tests = this.data.tests;
    const missed = (count) => (count === 1 ? _t("1 missed start") : _t("%s missed starts", count));
    const counts = [
      ["running", "info", "play_circle", bookings.filter((booking) => booking.status === "in_progress").length, (count) => _t("%s running", count)],
      ["overrun", "danger", "timer_off", bookings.filter((booking) => booking.overrun).length, (count) => _t("%s results overdue", count)],
      ["missed", "warning", "event_busy", bookings.filter((booking) => booking.missed).length, missed],
      ["late", "danger", "warning", tests.filter((test) => test.dueAt && test.dueAt < now).length, (count) => _t("%s past due", count)],
      ["risk", "warning", "hourglass_top", tests.filter((test) => test.at_risk).length, (count) => _t("%s at risk", count)],
      ["urgent", "danger", "priority_high", tests.filter((test) => test.priority === "urgent").length, (count) => _t("%s urgent", count)],
    ];
    return counts
      .filter(([key, , , count]) => count || this.state.flags[key])
      .map(([key, tone, icon, count, text]) => ({ key, tone, icon, text: text(count), active: Boolean(this.state.flags[key]) }));
  }

  get nextRun() {
    const now = this.state.now;
    const next = this.data.bookings
      .filter((booking) => booking.status === "scheduled" && booking.startAt && booking.startAt > now)
      .sort((a, b) => a.startAt - b.startAt)[0];
    return next && { id: next.id, text: _t("Next: %(time)s on %(machine)s", { time: this.dayTime(next.startAt), machine: next.machine }) };
  }

  // Links to the user's tasks and to what waits for their approval; a zero is left out.
  get workLinks() {
    const work = this.data.work;
    const links = [];
    if (work.tasks) {
      let text = work.overdue ? _t("%(tasks)s tasks, %(overdue)s overdue", work) : _t("%s tasks", work.tasks);
      if (work.tasks === 1) {
        text = work.overdue ? _t("1 task, overdue") : _t("1 task");
      }
      links.push({
        key: "tasks",
        tone: work.overdue ? "danger" : "primary",
        icon: "task_alt",
        text,
        run: () => this.action.doAction(MY_TASKS_ACTION),
      });
    }
    if (work.claimable) {
      links.push({ key: "claim", tone: "muted", icon: "inbox", text: _t("%s to claim", work.claimable), run: () => this.action.doAction(QUEUE_ACTION) });
    }
    const labels = {
      results: (count) => (count === 1 ? _t("1 result to approve") : _t("%s results to approve", count)),
      versions: (count) => (count === 1 ? _t("1 file version to sign") : _t("%s file versions to sign", count)),
      bookings: (count) => (count === 1 ? _t("1 booking to approve") : _t("%s bookings to approve", count)),
    };
    for (const [key, { model, waiting }] of Object.entries(APPROVALS)) {
      const ids = work.approvals[key];
      if (ids.length) {
        const name = labels[key](ids.length);
        links.push({ key, tone: "warning", icon: "fact_check", text: name, run: () => this.openList(model, ids, name, waiting) });
      }
    }
    return links;
  }

  async openList(model, ids, name, waiting) {
    await this.action.doAction({
      type: "ir.actions.act_window",
      name,
      res_model: model,
      views: [
        [false, "list"],
        [false, "form"],
      ],
      domain: [["id", "in", ids], ...waiting],
    });
  }

  // Lists

  // Today's to-do list: the bookings of today in time order, then the tests due by tonight that have no booking today.
  get todo() {
    const now = this.state.now;
    const today = now.startOf("day");
    const items = this.data.bookings
      .filter((booking) => (booking.startAt && booking.startAt.hasSame(today, "day")) || booking.status === "in_progress")
      .filter((booking) => this.bookingMatches(booking))
      .sort((a, b) => a.startAt - b.startAt)
      .map((booking) => ({
        key: `b${booking.id}`,
        kind: "booking",
        id: booking.id,
        testId: booking.test_id,
        // A running booking can start on another day, which its time then names.
        time: booking.startAt ? this.dayTime(booking.startAt) : "",
        title: `${booking.code} · ${booking.parameter}`,
        detail: [booking.machine, booking.method].filter(Boolean).join(" · "),
        ...this.bookingState(booking),
      }));
    const bookedToday = new Set(items.map((item) => item.testId));
    for (const test of this.data.tests) {
      if (test.dueAt && test.dueAt < today.endOf("day") && !bookedToday.has(test.id) && this.testMatches(test)) {
        items.push({
          key: `t${test.id}`,
          kind: "test",
          id: test.id,
          time: "",
          title: `${test.code} · ${test.parameter}`,
          detail: this.testNote(test),
          tone: test.dueAt < now ? "danger" : "warning",
          label: test.dueAt < now ? _t("Past due") : _t("Due %s", test.dueAt.toFormat("HH:mm")),
        });
      }
    }
    return items;
  }

  testNote(test) {
    if (test.result_status === "rejected") {
      return _t("Result rejected: %s", test.rejection_reason);
    }
    if (test.result_status === "none") {
      return _t("Draft result not sent yet");
    }
    return test.bookedAt ? _t("Booked %s", this.dayTime(test.bookedAt)) : _t("Not booked yet");
  }

  get tests() {
    const tests = this.data.tests.filter((test) => this.testMatches(test));
    if (this.state.sort === "due") {
      return [...tests].sort((a, b) => (a.dueAt || Infinity) - (b.dueAt || Infinity));
    }
    return tests;
  }

  get methods() {
    return this.data.methods.filter((method) => this.matchesText([method.name, ...method.machines]));
  }

  bookingState(booking) {
    const now = this.state.now;
    if (booking.overrun) {
      return { tone: "danger", label: _t("Past its end") };
    }
    if (booking.status === "in_progress") {
      return { tone: "info", label: _t("Running until %s", booking.endAt.toFormat("HH:mm")) };
    }
    if (booking.missed) {
      return { tone: "warning", label: _t("Start missed") };
    }
    if (booking.status === "proposed") {
      return { tone: "muted", label: _t("Waiting for approval") };
    }
    if (booking.startAt && booking.startAt > now) {
      return { tone: "primary", label: booking.startAt.toRelative() };
    }
    return { tone: "muted", label: "" };
  }

  dueLabel(test) {
    const now = this.state.now;
    if (!test.dueAt) {
      return { tone: "muted", text: _t("No due date") };
    }
    const days = Math.round(test.dueAt.startOf("day").diff(now.startOf("day"), "days").days);
    if (test.dueAt < now) {
      return { tone: "danger", text: days < 0 ? _t("%s d late", -days) : _t("Late since %s", test.dueAt.toFormat("HH:mm")) };
    }
    if (days === 0) {
      return { tone: "warning", text: _t("Today %s", test.dueAt.toFormat("HH:mm")) };
    }
    if (days === 1) {
      return { tone: "warning", text: _t("Tomorrow %s", test.dueAt.toFormat("HH:mm")) };
    }
    return { tone: days <= 3 ? "primary" : "muted", text: test.dueAt.toLocaleString({ weekday: "short", day: "numeric", month: "short" }) };
  }

  dayTime(moment) {
    const today = this.state.now.startOf("day");
    if (moment.hasSame(today, "day")) {
      return moment.toFormat("HH:mm");
    }
    if (moment.hasSame(today.plus({ days: 1 }), "day")) {
      return _t("tomorrow %s", moment.toFormat("HH:mm"));
    }
    return moment.toLocaleString({ weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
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

  shortDate(value) {
    return value ? deserializeDate(value).toLocaleString({ day: "numeric", month: "short", year: "numeric" }) : "";
  }

  // Machines

  get machineFilters() {
    const machines = this.data.machines;
    const count = (states) => machines.filter((machine) => states.includes(machine.state)).length;
    const filters = [];
    if (this.personal) {
      filters.push({ key: "mine", label: _t("My machines"), count: machines.filter((machine) => machine.used).length });
    }
    filters.push(
      { key: "all", label: _t("All"), count: machines.length },
      { key: "available", label: _t("Free now"), count: count(MACHINE_STATES.available) },
      { key: "busy", label: _t("Running"), count: count(MACHINE_STATES.busy) },
      { key: "overrun", label: _t("Past their end"), count: count(MACHINE_STATES.overrun) },
      { key: "unavailable", label: _t("Out of use"), count: count(UNAVAILABLE) }
    );
    return filters.filter((filter) => filter.key === "all" || filter.key === this.state.machineFilter || filter.count);
  }

  machineState(machine) {
    const freeAt = parse(machine.free_at);
    const next = parse(machine.next_booking);
    const labels = {
      available: _t("Free"),
      busy: _t("Running"),
      overrun: _t("Past its end"),
      maintenance: _t("In maintenance"),
      calibration_overdue: _t("Calibration overdue"),
      under_repair: _t("Under repair"),
      retired: _t("Retired"),
    };
    const tones = { available: "success", busy: "info", overrun: "danger", maintenance: "warning" };
    let status = "";
    // What a row shows beside the state's label, which already says "Free".
    let detail;
    if (machine.state === "available") {
      status = next ? _t("Free until %s", this.dayTime(next)) : _t("Free, nothing booked");
      detail = next ? _t("until %s", this.dayTime(next)) : _t("nothing booked");
    } else if (machine.state === "busy" || machine.state === "maintenance") {
      status = freeAt ? _t("Free from %s", this.dayTime(freeAt)) : "";
    } else if (machine.state === "overrun") {
      status = freeAt ? _t("Expected to end %s", this.dayTime(freeAt)) : _t("End not known yet");
    } else if (machine.state === "calibration_overdue") {
      status = _t("Calibrate it before use");
    }
    return { stateLabel: labels[machine.state], tone: tones[machine.state] || "danger", status, detail: detail ?? status };
  }

  // The first day the machine overview shows.
  get rangeStart() {
    return this.state.now.startOf("day").plus({ days: this.state.offset });
  }

  get rangeLabel() {
    const days = RANGE_DAYS[this.state.range];
    const start = this.rangeStart;
    if (days === 1) {
      const date = start.toLocaleString({ weekday: "long", day: "numeric", month: "short" });
      if (this.state.offset === 0) {
        return _t("Today, %s", date);
      }
      return this.state.offset === 1 ? _t("Tomorrow, %s", date) : date;
    }
    const end = start.plus({ days: days - 1 });
    return `${start.toLocaleString({ day: "numeric", month: "short" })} – ${end.toLocaleString({ day: "numeric", month: "short" })}`;
  }

  get canMove() {
    const days = RANGE_DAYS[this.state.range];
    return { back: this.state.offset > 0, forward: this.state.offset + days < LOOKAHEAD_DAYS };
  }

  setRange(range) {
    this.state.range = range;
    this.state.offset = Math.max(0, Math.min(this.state.offset, LOOKAHEAD_DAYS - RANGE_DAYS[range]));
  }

  move(step) {
    const days = RANGE_DAYS[this.state.range];
    this.state.offset = Math.max(0, Math.min(this.state.offset + step * days, LOOKAHEAD_DAYS - days));
  }

  // The machine booking overview: a row a machine, the working hours of each day side by side. Bookings sharing a run
  // are one bar; other people's bookings show only that the machine is taken.
  get overview() {
    const days = RANGE_DAYS[this.state.range];
    const start = this.rangeStart;
    const end = start.plus({ days });
    // A measurement past its end that its tester or head asked to keep holds the machine until its expected end, or
    // until now while that is not known.
    const until = (booking) => (booking.holds ? DateTime.max(booking.endAt, booking.expectedAt || this.state.now) : booking.endAt);
    const bookings = this.data.timeline.filter(
      (booking) => booking.startAt && booking.endAt && until(booking) > start && booking.startAt < end && this.bookingMatches(booking)
    );
    const hoursOf = (moment) => moment.diff(moment.startOf("day"), "hours").hours;
    let first = DAY_FIRST_HOUR;
    let last = DAY_LAST_HOUR;
    for (const booking of bookings) {
      // A booking reaching past the window is cut at its edge instead of stretching the working hours.
      const bookingEnd = until(booking);
      if (booking.startAt >= start) {
        first = Math.min(first, Math.floor(hoursOf(booking.startAt)));
      }
      if (bookingEnd <= end && bookingEnd.hasSame(booking.startAt, "day")) {
        last = Math.max(last, Math.ceil(hoursOf(bookingEnd)));
      }
    }
    const width = last - first;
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
    const step = { 1: 1, 3: 3, 7: 6 }[days];
    const ticks = [];
    const dayHeads = [];
    for (let index = 0; index < days; index++) {
      const day = start.plus({ days: index });
      dayHeads.push({
        key: day.toISODate(),
        label: day.toLocaleString({ weekday: "short", day: "numeric", month: "short" }),
        style: `left: ${(index / days) * 100}%; width: ${100 / days}%`,
        today: day.hasSame(this.state.now, "day"),
        weekend: day.weekday > 5,
      });
      for (let hour = first; hour < last; hour += step) {
        ticks.push({
          key: `${index}-${hour}`,
          left: ((index + (hour - first) / width) / days) * 100,
          label: String(hour).padStart(2, "0"),
          major: hour === first && index > 0,
        });
      }
    }
    const rows = this.overviewMachines(bookings).map((machine) => {
      const groups = new Map();
      for (const booking of bookings.filter((item) => item.machine_id === machine.id)) {
        const key = `${booking.own ? "own" : "other"}|${booking.method_id}|${booking.start}|${booking.end}`;
        if (!groups.has(key)) {
          groups.set(key, { key, items: [], start: position(booking.startAt), end: position(until(booking)) });
        }
        groups.get(key).items.push(booking);
      }
      const bars = [...groups.values()];
      const lanes = assignLanes(bars);
      const downtimes = machine.downtimes
        .filter((downtime) => downtime.endAt > start && downtime.startAt < end)
        .map((downtime, index) => {
          const left = position(downtime.startAt);
          return {
            key: index,
            title: `${downtime.name}\n${this.span(downtime.startAt, downtime.endAt)}`,
            style: `left: ${left}%; width: ${Math.max(position(downtime.endAt) - left, 0.4)}%`,
          };
        });
      return {
        key: machine.id,
        machine: { ...machine, ...this.machineState(machine) },
        selected: this.isSelected("machine", machine.id),
        height: lanes * LANE_HEIGHT + 6,
        unusable: UNAVAILABLE.includes(machine.state) && machine.state !== "maintenance",
        downtimes,
        bars: bars.map((bar) => this.overviewBar(bar)),
      };
    });
    // The now line shows only within the hours drawn, not pinned to an edge before or after them.
    const nowHour = hoursOf(this.state.now);
    const nowShown = this.state.now > start && this.state.now < end && nowHour >= first && nowHour <= last;
    const nowLeft = nowShown ? position(this.state.now) : null;
    return { rows, ticks, dayHeads: days > 1 ? dayHeads : [], now: nowLeft };
  }

  overviewMachines(bookings) {
    const { machineFilter, department, query, flags, tester } = this.state;
    const states = MACHINE_STATES[machineFilter];
    const withBars = new Set(bookings.filter((booking) => booking.own).map((booking) => booking.machine_id));
    const byName = query.trim() && !Object.values(flags).some(Boolean) && !tester;
    return this.data.machines
      .filter((machine) => {
        if (department && machine.department !== department && !withBars.has(machine.id)) {
          return false;
        }
        if ((machineFilter === "mine" && !machine.used) || (states && !states.includes(machine.state))) {
          return false;
        }
        return !this.filtering || withBars.has(machine.id) || (byName && this.matchesText([machine.name, machine.code, machine.location]));
      })
      .sort((a, b) => Number(b.used) - Number(a.used));
  }

  overviewBar(bar) {
    const lead = bar.items[0];
    const time = this.span(lead.startAt, lead.endAt);
    const style = `left: ${bar.start}%; width: ${Math.max(bar.end - bar.start, 0.5)}%; top: ${bar.lane * LANE_HEIGHT + 3}px`;
    if (!lead.own) {
      const count = bar.items.length;
      return {
        key: bar.key,
        own: false,
        label: count > 1 ? _t("Booked ×%s", count) : _t("Booked"),
        title: [time, lead.department].filter(Boolean).join("\n"),
        tone: "other",
        style,
      };
    }
    let tone = `status_${lead.status}`;
    if (bar.items.some((item) => item.overrun || item.at_risk)) {
      tone = "danger";
    } else if (bar.items.some((item) => item.missed)) {
      tone = "missed";
    } else if (bar.items.some((item) => item.priority === "urgent")) {
      tone = "urgent";
    }
    return {
      key: bar.key,
      own: true,
      id: lead.id,
      label: bar.items.length > 1 ? `${lead.method} ×${bar.items.length}` : `${lead.code} · ${lead.parameter}`,
      title: [time, ...bar.items.map((item) => [item.code, item.parameter, item.person].filter(Boolean).join(" · "))].join("\n"),
      tone,
      selected: this.isSelected("booking", lead.id),
      style,
    };
  }

  // The coming week, a column a day: the bookings in time order and the tests due that day.
  get week() {
    const today = this.state.now.startOf("day");
    const days = [];
    for (let offset = 0; offset < LOOKAHEAD_DAYS; offset++) {
      const day = today.plus({ days: offset });
      const key = day.toISODate();
      const bookings = this.data.bookings
        .filter((booking) => booking.startAt && booking.startAt.hasSame(day, "day") && this.bookingMatches(booking))
        .sort((a, b) => a.startAt - b.startAt)
        .map((booking) => {
          let tone = `status_${booking.status}`;
          if (booking.at_risk || booking.overrun) {
            tone = "danger";
          } else if (booking.priority === "urgent") {
            tone = "urgent";
          } else if (booking.priority === "due_soon") {
            tone = "soon";
          }
          return { ...booking, time: booking.startAt.toFormat("HH:mm"), tone, selected: this.isSelected("booking", booking.id) };
        });
      const due = this.data.tests.filter((test) => test.dueAt && test.dueAt.hasSame(day, "day") && this.testMatches(test));
      const open = this.state.openDay === key;
      days.push({
        key,
        weekday: day.toLocaleString({ weekday: "short" }),
        date: day.toLocaleString({ day: "numeric", month: "short" }),
        today: offset === 0,
        weekend: day.weekday > 5,
        bookings,
        due: open ? due : due.slice(0, DUE_SHOWN),
        more: due.length - DUE_SHOWN,
        open,
      });
    }
    return days;
  }

  toggleDay(day) {
    this.state.openDay = this.state.openDay === day.key ? null : day.key;
  }

  methodMinutes(method) {
    const hours = Math.floor(method.minutes / 60);
    const minutes = method.minutes % 60;
    if (!hours) {
      return _t("%s min", minutes);
    }
    return minutes ? _t("%(hours)s h %(minutes)s min", { hours, minutes }) : _t("%s h", hours);
  }

  methodFirst(method) {
    return this.dayTime(deserializeDateTime(method.first_start));
  }

  toggleMethod(method) {
    this.state.openMethod = this.state.openMethod === method.id ? null : method.id;
  }

  // Detail

  select(kind, id) {
    this.state.selected = this.isSelected(kind, id) ? null : { kind, id };
  }

  isSelected(kind, id) {
    const selected = this.state.selected;
    return Boolean(selected && selected.kind === kind && selected.id === id);
  }

  get detail() {
    const selected = this.state.selected;
    if (!selected) {
      return null;
    }
    if (selected.kind === "booking") {
      const booking = this.data.timeline.find((item) => item.own && item.id === selected.id) || this.data.bookings.find((item) => item.id === selected.id);
      return booking ? this.bookingDetail(booking) : null;
    }
    if (selected.kind === "test") {
      const test = this.data.tests.find((item) => item.id === selected.id);
      return test ? this.testDetail(test) : null;
    }
    const machine = this.data.machines.find((item) => item.id === selected.id);
    return machine ? this.machineDetail(machine) : null;
  }

  bookingDetail(booking) {
    const state = this.bookingState(booking);
    const statuses = { proposed: _t("Waiting for approval"), scheduled: _t("Scheduled"), in_progress: _t("Running") };
    const method = this.data.methods.find((item) => item.id === booking.method_id);
    // The other bookings sharing its run: the same machine, method and interval.
    const mates = this.data.timeline.filter(
      (item) => item.own && item.id !== booking.id && item.machine_id === booking.machine_id && item.method_id === booking.method_id && item.start === booking.start && item.end === booking.end
    );
    return {
      eyebrow: _t("Booking"),
      title: booking.code,
      subtitle: booking.parameter,
      pill: { tone: state.tone, text: state.label || statuses[booking.status] },
      flags: this.flagsOf(booking),
      facts: [
        { key: "time", label: _t("Time"), value: this.span(booking.startAt, booking.endAt) },
        booking.overrun && { key: "expected", label: _t("Expected end"), value: booking.expectedAt ? this.dayTime(booking.expectedAt) : _t("Not known yet") },
        { key: "machine", label: _t("Machine"), value: booking.machine, machineId: booking.machine_id },
        { key: "place", label: _t("Place"), value: booking.location },
        { key: "method", label: _t("Method"), value: booking.method },
        { key: "tester", label: _t("Tester"), value: booking.person },
        { key: "booked_by", label: _t("Booked by"), value: booking.booked_by || _t("The plan") },
        !this.personal && { key: "department", label: _t("Department"), value: booking.department },
        { key: "due", label: _t("Due"), value: booking.dueAt ? this.dayTime(booking.dueAt) : "" },
        { key: "status", label: _t("Status"), value: statuses[booking.status] },
      ].filter((fact) => fact && fact.value),
      warnings: (booking.warning || "").split("\n").filter(Boolean),
      steps: method ? method.steps : [],
      runs: [],
      downtimes: [],
      coming: [],
      mates: mates.map((item) => ({ id: item.id, title: `${item.code} · ${item.parameter}`, person: item.person })),
      actions: [
        booking.can_start && { key: "start", label: _t("Start"), primary: true, run: () => this.run(BOOKING_MODEL, "action_start", booking.id) },
        booking.can_enter_result && { key: "result", label: _t("Enter result"), primary: !booking.can_start, run: () => this.run(TEST_MODEL, "action_enter_result", booking.test_id) },
        booking.can_book && { key: "book", label: _t("Book Machine"), run: () => this.run(BOOKING_MODEL, "action_book", booking.id) },
        { key: "booking", label: _t("Open booking"), run: () => this.openRecord(BOOKING_MODEL, booking.id) },
        { key: "test", label: _t("Open test"), run: () => this.openRecord(TEST_MODEL, booking.test_id) },
      ].filter(Boolean),
    };
  }

  // Runs a record's action from the board, opening what it returns, and reads the board again after.
  async run(model, method, id) {
    const action = await this.orm.call(model, method, [[id]]);
    if (action && typeof action === "object") {
      await this.action.doAction(action, { onClose: this.reloadOnClose });
    } else {
      await this.load();
    }
  }

  testDetail(test) {
    const due = this.dueLabel(test);
    const statuses = { waiting: _t("Waiting"), assigned: _t("Assigned"), testing: _t("Testing") };
    const actions = [
      test.can_enter_result && { key: "result", label: test.result_status === "none" ? _t("Continue result") : _t("Enter result"), primary: true, run: () => this.run(TEST_MODEL, "action_enter_result", test.id) },
      test.can_book && { key: "book", label: _t("Book Machine"), primary: !test.can_enter_result, run: () => this.run(BOOKING_MODEL, "action_book", test.booking_id) },
      { key: "test", label: _t("Open test"), run: () => this.openRecord(TEST_MODEL, test.id) },
      test.booking_id && { key: "booking", label: _t("Open booking"), run: () => this.openRecord(BOOKING_MODEL, test.booking_id) },
    ].filter(Boolean);
    return {
      eyebrow: _t("Test"),
      title: test.code,
      subtitle: test.parameter,
      pill: { tone: due.tone, text: due.text },
      flags: this.flagsOf(test),
      facts: [
        { key: "due", label: _t("Due"), value: test.dueAt ? this.dayTime(test.dueAt) : _t("No due date") },
        { key: "reason", label: _t("Why urgent"), value: test.urgent_reason },
        { key: "rejected", label: _t("Rejected"), value: test.rejection_reason },
        { key: "draft", label: _t("Result"), value: test.result_status === "none" ? _t("Draft, not sent yet") : "" },
        { key: "booked", label: _t("Booked"), value: test.bookedAt ? this.span(test.bookedAt, test.bookedUntil) : _t("Not booked yet") },
        { key: "machine", label: _t("Machine"), value: test.machine },
        { key: "method", label: _t("Method"), value: test.method },
        { key: "tester", label: _t("Tester"), value: test.person },
        !this.personal && { key: "department", label: _t("Department"), value: test.department },
        { key: "status", label: _t("Status"), value: statuses[test.status] },
      ].filter((fact) => fact && fact.value),
      warnings: [],
      steps: [],
      runs: [],
      downtimes: [],
      coming: [],
      mates: [],
      actions,
    };
  }

  machineDetail(machine) {
    const state = this.machineState(machine);
    const now = this.state.now;
    const coming = this.data.bookings
      .filter((booking) => booking.machine_id === machine.id && booking.endAt && booking.endAt > now)
      .sort((a, b) => a.startAt - b.startAt);
    return {
      eyebrow: _t("Machine"),
      title: machine.name,
      subtitle: machine.code,
      pill: { tone: state.tone, text: state.stateLabel },
      flags: [],
      facts: [
        { key: "now", label: _t("Now"), value: state.status },
        { key: "place", label: _t("Place"), value: machine.location },
        { key: "department", label: _t("Department"), value: machine.department },
        { key: "calibration", label: _t("Calibrated until"), value: this.shortDate(machine.calibration_date) },
        { key: "maintenance", label: _t("Next maintenance"), value: this.shortDate(machine.maintenance_date) },
      ].filter((fact) => fact.value),
      runs: machine.run.map((run, index) => ({
        key: index,
        method: run.method,
        time: this.span(parse(run.start), parse(run.end)),
        load: run.capacity > 1 ? _t("%(samples)s/%(capacity)s samples", run) : run.codes.join(", "),
        testers: run.testers.join(", "),
      })),
      downtimes: machine.downtimes.map((downtime, index) => ({ key: index, name: downtime.name, time: this.span(downtime.startAt, downtime.endAt) })),
      coming: coming.map((booking) => ({
        id: booking.id,
        time: this.span(booking.startAt, booking.endAt),
        title: `${booking.code} · ${booking.parameter}`,
        person: this.personal ? "" : booking.person,
      })),
      warnings: machine.warnings,
      mates: [],
      steps: [],
      actions: [{ key: "schedule", label: _t("Machine schedule"), primary: true, run: () => this.openSchedule() }],
    };
  }

  flagsOf(item) {
    const flags = [];
    if (item.priority === "urgent") {
      flags.push({ key: "urgent", tone: "danger", text: _t("Urgent") });
    } else if (item.priority === "due_soon" && !(item.dueAt && item.dueAt < this.state.now)) {
      flags.push({ key: "soon", tone: "warning", text: _t("Due soon") });
    }
    if (item.at_risk) {
      flags.push({ key: "risk", tone: "warning", text: _t("At risk") });
    }
    if (item.pinned) {
      flags.push({ key: "pinned", tone: "muted", text: _t("Pinned") });
    }
    return flags;
  }

  async openRecord(model, id) {
    await this.action.doAction({ type: "ir.actions.act_window", res_model: model, res_id: id, views: [[false, "form"]] });
  }

  async openSchedule() {
    await this.action.doAction("sol_laboratory.action_medilab_machine_booking");
  }
}

registry.category("actions").add("sol_laboratory.operations_board", OperationsBoard);
