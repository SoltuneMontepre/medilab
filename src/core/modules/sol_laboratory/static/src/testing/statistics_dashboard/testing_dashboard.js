import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { DashboardChart, chartColors, fade, pointerOnHover } from "./dashboard_chart";
import { bucketMeasures, buckets, defaultInterval, departmentMeasures, periodLabel, periodPresets, summarize, withDates } from "./dashboard_measures";
import { RecordsTable, STATUS_TONES } from "./records_table";

const { DateTime } = luxon;

const STATISTIC_MODEL = "medilab.testing.statistic";
const SAMPLE_TEST_MODEL = "medilab.sample.test";
const DEFAULT_PRESET = "this_month";
const SPARK_POINTS = 12;
const TOP_LATE = 5;
const TOP_PEOPLE = 8;
const STATUS_ORDER = ["waiting", "assigned", "testing", "outsourced", "result_entered", "approved", "cancelled"];

const days = (value) => formatFloat(value, { digits: [16, 1] });
const percent = (value) => `${formatFloat(value, { digits: [16, 1] })}%`;

// The headline figures: what each counts, whether over the period or at its end, and which way is better. Every
// figure counts sample tests; a period figure counts what happened during it, a snapshot what was open at its end.
const KPIS = [
  {
    key: "received",
    label: _t("Tests received"),
    icon: "inbox",
    basis: _t("By sample receipt"),
    help: _t("Sample tests whose sample the laboratory received during the period."),
    better: null,
    spark: "received",
    format: formatInteger,
  },
  {
    key: "completed",
    label: _t("Tests completed"),
    icon: "task_alt",
    basis: _t("By first approval"),
    help: _t("Sample tests first approved during the period. Sending a result back or correcting it later does not move it."),
    better: "up",
    spark: "completed",
    format: formatInteger,
  },
  {
    key: "in_progress",
    label: _t("Tests in progress"),
    icon: "hourglass_empty",
    snapshot: true,
    help: _t(
      "Sample tests that had reached their department and were neither approved nor cancelled at the end of the period, or now while it lasts.",
    ),
    better: null,
    spark: "open",
    format: formatInteger,
  },
  {
    key: "overdue",
    label: _t("Tests overdue"),
    icon: "warning",
    snapshot: true,
    help: _t("Tests in progress at the end of the period, or now, whose internal due date had passed. They are part of the tests in progress."),
    better: "down",
    spark: "overdue",
    format: formatInteger,
    alert: true,
  },
  {
    key: "tat_days",
    label: _t("Average TAT"),
    icon: "timer",
    basis: _t("By first approval"),
    help: _t("Average days from the sample's receipt to the test's first approval, over the tests completed during the period."),
    better: "down",
    spark: "tat",
    format: (value) => _t("%s days", days(value)),
    delta: (value) => _t("%s days", days(value)),
  },
  {
    key: "on_time",
    label: _t("On time"),
    icon: "check_circle",
    basis: _t("By first approval"),
    help: _t("Share of the tests completed during the period that were first approved by their internal due date."),
    better: "up",
    spark: "onTime",
    format: percent,
    delta: (value) => _t("%s pts", formatFloat(value, { digits: [16, 1] })),
  },
];

const INTERVALS = [
  { key: "day", label: _t("Daily") },
  { key: "week", label: _t("Weekly") },
  { key: "month", label: _t("Monthly") },
];

export class TestingDashboard extends Component {
  static template = "sol_laboratory.TestingDashboard";
  static components = { DashboardChart, RecordsTable };
  props = useProps(standardActionServiceProps);

  setup() {
    this.orm = useService("orm");
    this.dialog = useService("dialog");
    const preset = periodPresets().find((candidate) => candidate.key === DEFAULT_PRESET);
    this.state = proxy({
      period: { from: preset.from, to: preset.to, preset: DEFAULT_PRESET },
      custom: { open: false, from: preset.from, to: preset.to },
      department: 0,
      interval: defaultInterval(preset.from, preset.to),
      data: null,
      version: 0,
      loading: true,
      error: null,
      drawer: null,
      drawerCount: 0,
    });
    // The period's tests stay out of the reactive state: there can be thousands, and charts read them on every render.
    this.tests = [];
    this.drawerTests = [];
    this.onKeydown = (event) => {
      // A dialog opened from the drawer takes Escape first.
      if (event.key === "Escape" && this.state.drawer && !document.querySelector(".modal")) {
        this.closeDrawer();
      }
    };
    onWillStart(() => this.load());
    onMounted(() => document.addEventListener("keydown", this.onKeydown));
    onWillUnmount(() => document.removeEventListener("keydown", this.onKeydown));
  }

  // Loading

  async load() {
    this.state.loading = true;
    this.state.error = null;
    const { from, to } = this.state.period;
    try {
      const data = await this.orm.silent.call(STATISTIC_MODEL, "get_dashboard_data", [from, to, this.state.department || false]);
      this.tests = withDates(data.tests);
      delete data.tests;
      this.state.data = data;
      this.state.version += 1;
    } catch (error) {
      this.state.error = error.data?.message || error.message || _t("The figures could not be read.");
    } finally {
      this.state.loading = false;
    }
  }

  get data() {
    return this.state.data;
  }

  get now() {
    return deserializeDateTime(this.data.period.now);
  }

  get showCustomer() {
    return this.tests.some((test) => test.customer || test.sample_name);
  }

  // Period and filters

  get presets() {
    return periodPresets();
  }

  get periodText() {
    return periodLabel(this.state.period.from, this.state.period.to);
  }

  get previousText() {
    return this.data ? periodLabel(this.data.period.previous_from, this.data.period.previous_to) : "";
  }

  get customInvalid() {
    const { from, to } = this.state.custom;
    return !from || !to || to < from;
  }

  choosePreset(preset) {
    this.state.custom.open = false;
    this.setPeriod(preset.from, preset.to, preset.key);
  }

  toggleCustom() {
    this.state.custom.open = !this.state.custom.open;
    if (this.state.custom.open) {
      this.state.custom.from = this.state.period.from;
      this.state.custom.to = this.state.period.to;
    }
  }

  applyCustom() {
    if (this.customInvalid) {
      return;
    }
    this.state.custom.open = false;
    this.setPeriod(this.state.custom.from, this.state.custom.to, "custom");
  }

  resetPeriod() {
    const preset = this.presets.find((candidate) => candidate.key === DEFAULT_PRESET);
    this.state.custom.open = false;
    this.state.custom.from = preset.from;
    this.state.custom.to = preset.to;
    this.setPeriod(preset.from, preset.to, DEFAULT_PRESET);
  }

  setPeriod(from, to, preset) {
    this.state.period = { from, to, preset };
    this.state.interval = defaultInterval(from, to);
    this.state.drawer = null;
    this.load();
  }

  setDepartment(value) {
    this.state.department = parseInt(value, 10) || 0;
    this.state.drawer = null;
    this.load();
  }

  setInterval(interval) {
    this.state.interval = interval;
  }

  get intervals() {
    return INTERVALS;
  }

  get canChooseDepartment() {
    return this.data && (this.data.all_departments || this.data.departments.length > 1);
  }

  // Figures

  // Figures read by several charts in one render, worked out once per load and grouping.
  memo(name, compute) {
    const key = `${this.state.version}|${this.state.interval}`;
    this.memos ||= {};
    if (this.memos[name]?.key !== key) {
      this.memos[name] = { key, value: compute() };
    }
    return this.memos[name].value;
  }

  get buckets() {
    return this.memo("buckets", () => {
      const { from, to } = this.state.period;
      return bucketMeasures(this.tests, buckets(from, to, this.state.interval), this.now);
    });
  }

  get sparkBuckets() {
    return this.memo("sparks", () => this.sparkRows());
  }

  sparkRows() {
    const { from, to } = this.state.period;
    const interval = this.state.interval === "day" && this.buckets.length > SPARK_POINTS * 3 ? "week" : this.state.interval;
    return bucketMeasures(this.tests, buckets(from, to, interval), this.now).filter((bucket) => !bucket.future);
  }

  get kpis() {
    const { current, previous } = this.data.kpis;
    const sparks = this.sparkBuckets;
    return KPIS.map((kpi) => {
      const value = current[kpi.key];
      const before = previous[kpi.key];
      return {
        ...kpi,
        value,
        text: value === null ? "–" : kpi.format(value),
        scope: kpi.snapshot ? this.asOfText : _t("During the period · %s", kpi.basis),
        detail: this.kpiDetail(kpi.key, current),
        change: this.change(kpi, value, before),
        tone: kpi.alert && value ? "danger" : "",
        spark: this.sparkConfig(
          sparks.map((bucket) => {
            const measure = bucket[kpi.spark];
            return Array.isArray(measure) ? measure.length : measure;
          }),
        ),
      };
    });
  }

  // When the snapshot figures are counted: the end of the period, or now while it lasts.
  get asOfText() {
    const moment = deserializeDateTime(this.data.period.moment);
    const end = deserializeDateTime(this.data.period.end);
    return moment < end ? _t("As of now") : _t("As of %s", periodLabel(this.state.period.to, this.state.period.to));
  }

  // How many tests a figure rests on, so a share of one test does not read like a trend.
  kpiDetail(key, current) {
    if (key === "received") {
      return _t("from %s samples", formatInteger(current.samples_received));
    }
    if (key === "tat_days" && current.timed) {
      return _t("over %s completed tests", formatInteger(current.timed));
    }
    if (key === "on_time" && current.completed) {
      return _t("%(count)s of %(total)s tests", {
        count: formatInteger(Math.round((current.on_time * current.completed) / 100)),
        total: formatInteger(current.completed),
      });
    }
    if (key === "overdue" && current.in_progress) {
      return _t("of %s in progress", formatInteger(current.in_progress));
    }
    return "";
  }

  // The change from the previous period, coloured by whether the figure is better higher or lower.
  change(kpi, value, before) {
    const previous = this.previousText;
    if (value === null || before === null || before === undefined) {
      return {
        text: _t("No comparison"),
        icon: "trending_flat",
        tone: "muted",
        tooltip:
          value === null
            ? _t("No tests were completed during this period.")
            : _t("No tests were completed during the previous period, %s.", previous),
      };
    }
    const delta = value - before;
    const direction = Math.sign(Math.round(delta * 10));
    // A figure neither better higher nor lower moves in the neutral blue; only a change for the better or worse is green or red.
    let tone = direction ? "info" : "muted";
    if (direction && kpi.better) {
      tone = direction > 0 === (kpi.better === "up") ? "success" : "danger";
    }
    const sign = { 1: "+", [-1]: "−", 0: "" }[direction];
    // Counts change by an amount and a share of the previous count; averages and shares in their own unit.
    let amount = kpi.delta ? kpi.delta(Math.abs(delta)) : formatInteger(Math.abs(delta));
    if (!kpi.delta && before) {
      amount = `${amount} (${sign}${percent((Math.abs(delta) / before) * 100)})`;
    }
    return {
      text: direction ? _t("%(sign)s%(amount)s vs previous period", { sign, amount }) : _t("No change"),
      icon: { 1: "trending_up", [-1]: "trending_down", 0: "trending_flat" }[direction],
      tone,
      tooltip: _t("%(current)s: %(value)s · Previous period %(previous)s: %(before)s", {
        current: this.periodText,
        value: kpi.format(value),
        previous,
        before: kpi.format(before),
      }),
    };
  }

  sparkConfig(values) {
    const colors = chartColors();
    return {
      type: "line",
      data: {
        labels: values.map((_value, index) => index),
        datasets: [
          {
            data: values,
            borderColor: colors.primary,
            backgroundColor: fade(colors.primary, 0.12),
            borderWidth: 1.5,
            pointRadius: 0,
            fill: true,
            tension: 0.35,
            spanGaps: true,
          },
        ],
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        events: [],
        plugins: { legend: { display: false }, tooltip: { enabled: false } },
        scales: { x: { display: false }, y: { display: false, beginAtZero: true } },
      },
    };
  }

  // Sample volume

  get volumeConfig() {
    return this.volumeChart(this.buckets, (bucket, figure) => this.openBucket(bucket, figure));
  }

  // Tests received and completed in each day, week or month: activity, not a running total.
  volumeChart(periodBuckets, onOpen) {
    const colors = chartColors();
    const series = [
      { key: "received", label: _t("Received"), color: colors.primary },
      { key: "completed", label: _t("Completed"), color: colors.success },
    ];
    return {
      type: "bar",
      data: {
        labels: periodBuckets.map((bucket) => bucket.label),
        datasets: series.map((line) => ({
          label: line.label,
          data: periodBuckets.map((bucket) => (bucket.future ? null : bucket[line.key].length)),
          backgroundColor: line.color,
          borderRadius: 3,
          maxBarThickness: 18,
        })),
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        onHover: pointerOnHover,
        onClick: (_event, elements) => {
          if (elements.length) {
            const element = elements[0];
            onOpen(periodBuckets[element.index], series[element.datasetIndex].key);
          }
        },
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true } },
          tooltip: { callbacks: { title: (items) => periodBuckets[items[0].dataIndex].title } },
        },
        scales: {
          x: { grid: { display: false } },
          y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: colors.grid } },
        },
      },
    };
  }

  // Status

  get statuses() {
    const received = this.tests.filter((test) => test.is_received);
    const counts = new Map();
    for (const test of received) {
      const entry = counts.get(test.status) || { key: test.status, label: test.status_label, count: 0 };
      entry.count += 1;
      counts.set(test.status, entry);
    }
    const colors = chartColors();
    const palette = {
      warning: [colors.warning, fade(colors.warning, 0.55)],
      info: [colors.info, colors.primary, fade(colors.info, 0.5)],
    };
    const used = {};
    return [...counts.values()]
      .sort((a, b) => STATUS_ORDER.indexOf(a.key) - STATUS_ORDER.indexOf(b.key))
      .map((status) => {
        const tone = STATUS_TONES[status.key] || "muted";
        const shades = palette[tone] || [colors[tone] || colors.muted];
        used[tone] = (used[tone] ?? -1) + 1;
        return {
          ...status,
          tone,
          color: shades[used[tone] % shades.length],
          share: (100 * status.count) / received.length,
          shareText: percent((100 * status.count) / received.length),
        };
      });
  }

  get receivedCount() {
    return this.data.kpis.current.received;
  }

  get statusConfig() {
    const statuses = this.statuses;
    return {
      type: "doughnut",
      data: {
        labels: statuses.map((status) => status.label),
        datasets: [{ data: statuses.map((status) => status.count), backgroundColor: statuses.map((status) => status.color), borderWidth: 2 }],
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        cutout: "68%",
        onHover: pointerOnHover,
        onClick: (_event, elements) => elements.length && this.openStatus(statuses[elements[0].index]),
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: { label: (item) => `${item.label}: ${formatInteger(item.raw)} (${statuses[item.dataIndex].shareText})` },
          },
        },
      },
    };
  }

  // Turnaround

  get tatConfig() {
    const colors = chartColors();
    const periodBuckets = this.buckets;
    return {
      type: "line",
      data: {
        labels: periodBuckets.map((bucket) => bucket.label),
        datasets: [
          {
            label: _t("Actual TAT"),
            data: periodBuckets.map((bucket) => bucket.tat),
            borderColor: colors.primary,
            backgroundColor: colors.primary,
            borderWidth: 2,
            pointRadius: 3,
            pointHoverRadius: 6,
            tension: 0.3,
            spanGaps: false,
          },
          {
            label: _t("Target TAT"),
            data: periodBuckets.map((bucket) => bucket.target),
            borderColor: colors.muted,
            backgroundColor: colors.muted,
            borderDash: [5, 4],
            borderWidth: 1.5,
            pointRadius: 2,
            tension: 0.3,
            spanGaps: false,
          },
        ],
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        onHover: pointerOnHover,
        onClick: (_event, elements) => elements.length && this.openBucket(periodBuckets[elements[0].index], "completed"),
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true } },
          tooltip: {
            callbacks: {
              title: (items) => periodBuckets[items[0].dataIndex].title,
              label: (item) => `${item.dataset.label}: ${item.raw === null ? "–" : _t("%s days", days(item.raw))}`,
            },
          },
        },
        scales: {
          x: { grid: { display: false } },
          y: { beginAtZero: true, title: { display: true, text: _t("Days") }, grid: { color: colors.grid } },
        },
      },
    };
  }

  get tatSummary() {
    const { tat_days: tat, timed } = this.data.kpis.current;
    const targeted = this.tests.filter((test) => test.is_completed && test.target_days !== null);
    const target = targeted.length ? targeted.reduce((sum, test) => sum + test.target_days, 0) / targeted.length : null;
    return {
      actual: tat === null ? "–" : _t("%s days", days(tat)),
      target: target === null ? "–" : _t("%s days", days(target)),
      count: _t("over %s completed tests", formatInteger(timed)),
    };
  }

  get lateTests() {
    return this.tests
      .filter((test) => test.is_completed && test.tat_days !== null && test.target_days !== null && test.tat_days > test.target_days)
      .sort((a, b) => b.tat_days - b.target_days - (a.tat_days - a.target_days));
  }

  get lateShown() {
    return this.lateTests.slice(0, TOP_LATE).map((test) => ({
      ...test,
      overText: _t("+%s days", days(test.tat_days - test.target_days)),
      tatText: _t("%(tat)s of %(target)s days", { tat: days(test.tat_days), target: days(test.target_days) }),
    }));
  }

  // Departments

  get departments() {
    return this.memo("departments", () => this.departmentRows());
  }

  departmentRows() {
    const chosen = this.state.department;
    const shown = this.data.departments.filter((department) => !chosen || department.id === chosen);
    return departmentMeasures(this.tests, shown).map((department) => ({
      ...department,
      completionText: department.completion === null ? "–" : percent(department.completion),
      completionCount: _t("%(completed)s of %(total)s", {
        completed: formatInteger(department.completed),
        total: formatInteger(department.completed + department.in_progress),
      }),
      completionWidth: department.completion || 0,
      tatText: department.tat_days === null ? "–" : days(department.tat_days),
      onTimeText: department.on_time === null ? "–" : percent(department.on_time),
    }));
  }

  // Workload and backlog

  get backlogConfig() {
    const colors = chartColors();
    const departments = this.departments.filter((department) => department.in_progress);
    return {
      type: "bar",
      data: {
        labels: departments.map((department) => department.name),
        datasets: [
          {
            label: _t("On time"),
            data: departments.map((department) => department.in_progress - department.overdue),
            backgroundColor: colors.info,
            borderRadius: 4,
          },
          {
            label: _t("Overdue"),
            data: departments.map((department) => department.overdue),
            backgroundColor: colors.danger,
            borderRadius: 4,
          },
        ],
      },
      options: {
        indexAxis: "y",
        maintainAspectRatio: false,
        animation: false,
        onHover: pointerOnHover,
        onClick: (_event, elements) => {
          if (elements.length) {
            const department = departments[elements[0].index];
            this.openBacklog(department, elements[0].datasetIndex === 1 ? "overdue" : "in_progress");
          }
        },
        plugins: { legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true } } },
        scales: {
          x: { stacked: true, beginAtZero: true, ticks: { precision: 0 }, grid: { color: colors.grid } },
          y: { stacked: true, grid: { display: false } },
        },
      },
    };
  }

  get hasBacklog() {
    return this.tests.some((test) => test.is_open);
  }

  get backlogTrendConfig() {
    const colors = chartColors();
    const periodBuckets = this.buckets;
    return {
      type: "line",
      data: {
        labels: periodBuckets.map((bucket) => bucket.label),
        datasets: [
          {
            label: _t("In progress"),
            data: periodBuckets.map((bucket) => (bucket.future ? null : bucket.open.length)),
            borderColor: colors.warning,
            backgroundColor: fade(colors.warning, 0.1),
            fill: true,
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 5,
            tension: 0.3,
          },
          {
            label: _t("Overdue"),
            data: periodBuckets.map((bucket) => (bucket.future ? null : bucket.overdue.length)),
            borderColor: colors.danger,
            backgroundColor: colors.danger,
            borderWidth: 2,
            pointRadius: 0,
            pointHoverRadius: 5,
            tension: 0.3,
          },
        ],
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        onHover: pointerOnHover,
        onClick: (_event, elements) =>
          elements.length && this.openBucket(periodBuckets[elements[0].index], elements[0].datasetIndex ? "overdue" : "in_progress"),
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true } },
          tooltip: { callbacks: { title: (items) => periodBuckets[items[0].dataIndex].title } },
        },
        scales: {
          x: { grid: { display: false } },
          y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: colors.grid } },
        },
      },
    };
  }

  get bookedTotal() {
    const hours = this.data.people.reduce((sum, person) => sum + person.hours, 0);
    const bookings = this.data.people.reduce((sum, person) => sum + person.bookings, 0);
    return _t("%(hours)s h in %(bookings)s bookings", {
      hours: formatFloat(hours, { digits: [16, 1] }),
      bookings: formatInteger(bookings),
    });
  }

  get people() {
    const people = this.data.people.slice(0, TOP_PEOPLE);
    const most = Math.max(1, ...people.map((person) => person.hours));
    return people.map((person) => ({
      ...person,
      hoursText: _t("%s h", formatFloat(person.hours, { digits: [16, 1] })),
      bookingsText: _t("%s bookings", formatInteger(person.bookings)),
      width: (100 * person.hours) / most,
    }));
  }

  // Details

  openDrawer({ tests, ...drawer }) {
    this.drawerTests = tests;
    this.state.drawerCount += 1;
    this.state.drawer = {
      key: this.state.drawerCount,
      tableKey: this.state.drawerCount,
      figure: "",
      status: "",
      department: 0,
      sort: "received",
      ...drawer,
    };
  }

  // A department of the breakdown narrows the drawer's tests to it; choosing it again shows them all.
  toggleBreakdown(item) {
    const drawer = this.state.drawer;
    drawer.department = drawer.department === item.id ? 0 : item.id;
    this.state.drawerCount += 1;
    drawer.tableKey = this.state.drawerCount;
  }

  closeDrawer() {
    this.state.drawer = null;
  }

  openKpi(kpi) {
    const figures = { tat_days: "completed", on_time: "completed" };
    const figure = figures[kpi.key] || kpi.key;
    const tests = this.tests.filter((test) => {
      const flags = {
        received: test.is_received,
        completed: test.is_completed,
        in_progress: test.is_open,
        overdue: test.is_overdue,
      };
      return flags[figure];
    });
    this.openDrawer({
      kind: "kpi",
      title: kpi.label,
      subtitle: `${kpi.scope} · ${this.periodText}`,
      help: kpi.help,
      value: kpi.text,
      tone: kpi.tone,
      change: kpi.change,
      tests,
      breakdown: departmentMeasures(tests).map((department) => ({
        name: department.name,
        id: department.id,
        count: department.tests.length,
        share: (100 * department.tests.length) / Math.max(1, tests.length),
      })),
      sort: { overdue: "days_overdue", tat_days: "tat" }[kpi.key] || "received",
    });
  }

  openBucket(bucket, figure, departmentId = null) {
    const tests = this.tests.filter(
      (test) =>
        (departmentId === null || (test.department_id || 0) === departmentId) &&
        ((test.received && test.received >= bucket.start && test.received < bucket.end) ||
          (test.approved && test.approved >= bucket.start && test.approved < bucket.end) ||
          bucket.open.includes(test)),
    );
    const open = new Set(bucket.open);
    const overdue = new Set(bucket.overdue);
    const marked = tests.map((test) => ({
      ...test,
      is_received: test.is_received && test.received >= bucket.start && test.received < bucket.end,
      is_completed: test.is_completed && test.approved >= bucket.start && test.approved < bucket.end,
      is_open: open.has(test),
      is_overdue: overdue.has(test),
    }));
    this.openDrawer({
      kind: "bucket",
      title: bucket.title,
      subtitle: _t("Tests received, completed or in progress"),
      tests: marked,
      summary: this.summaryCards(summarize(marked)),
      figure,
    });
  }

  openStatus(status) {
    this.openDrawer({
      kind: "status",
      title: status.label,
      subtitle: _t("Received in %(period)s · %(count)s tests, %(share)s", {
        period: this.periodText,
        count: formatInteger(status.count),
        share: percent(status.share),
      }),
      tests: this.tests.filter((test) => test.is_received && test.status === status.key),
    });
  }

  openLate() {
    this.openDrawer({
      kind: "late",
      title: _t("Over target TAT"),
      subtitle: _t("Completed in %s after their target turnaround", this.periodText),
      tests: this.lateTests,
      figure: "late",
      sort: "tat",
    });
  }

  openDepartment(department) {
    const tests = this.tests.filter((test) => (test.department_id || 0) === department.id);
    this.openDrawer({
      kind: "department",
      title: department.name,
      subtitle: this.periodText,
      tests,
      summary: this.summaryCards(summarize(tests)),
      departmentId: department.id,
    });
  }

  openBacklog(department, figure) {
    this.openDrawer({
      kind: "backlog",
      title: _t("Backlog: %s", department.name),
      subtitle: _t("In progress at the end of %s", this.periodText),
      tests: this.tests.filter((test) => test.is_open && (test.department_id || 0) === department.id),
      figure,
      sort: "days_overdue",
    });
  }

  // The volume chart of the department the drawer shows, kept out of the state because Chart.js changes it.
  get drawerChart() {
    const drawer = this.state.drawer;
    if (!drawer || drawer.kind !== "department") {
      return null;
    }
    const tests = this.tests.filter((test) => (test.department_id || 0) === drawer.departmentId);
    const { from, to } = this.state.period;
    const periodBuckets = bucketMeasures(tests, buckets(from, to, this.state.interval), this.now);
    return this.volumeChart(periodBuckets, (bucket, figure) => this.openBucket(bucket, figure, drawer.departmentId));
  }

  summaryCards(summary) {
    return [
      { key: "received", label: _t("Received"), text: formatInteger(summary.received) },
      { key: "completed", label: _t("Completed"), text: formatInteger(summary.completed) },
      { key: "in_progress", label: _t("In progress"), text: formatInteger(summary.in_progress) },
      { key: "overdue", label: _t("Overdue"), text: formatInteger(summary.overdue), danger: summary.overdue > 0 },
      { key: "tat", label: _t("Average TAT"), text: summary.tat_days === null ? "–" : _t("%s days", days(summary.tat_days)) },
      { key: "on_time", label: _t("On time"), text: summary.on_time === null ? "–" : percent(summary.on_time) },
    ];
  }

  get exportName() {
    return `testing-${this.state.period.from}-${this.state.period.to}`;
  }

  openTest(test) {
    this.dialog.add(FormViewDialog, {
      resModel: SAMPLE_TEST_MODEL,
      resId: test.id,
      title: `${test.code} · ${test.parameter}`,
      readonly: true,
      preventEdit: true,
      preventCreate: true,
    });
  }
}

registry.category("actions").add("sol_laboratory.testing_dashboard", TestingDashboard);
