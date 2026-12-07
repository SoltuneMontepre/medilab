import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { downloadFile } from "@web/core/network/download";
import { formatFloat } from "@web/views/fields/formatters";
import { toCsv } from "./dashboard_measures";

const { DateTime } = luxon;

const PAGE_SIZES = [20, 50, 100];

// The status badge of a test, coloured by meaning.
export const STATUS_TONES = {
  waiting: "warning",
  assigned: "info",
  testing: "info",
  outsourced: "info",
  result_entered: "warning",
  approved: "success",
  cancelled: "danger",
};

export const FIGURES = {
  received: { label: _t("Received"), test: (row) => row.is_received },
  completed: { label: _t("Completed"), test: (row) => row.is_completed },
  in_progress: { label: _t("In progress"), test: (row) => row.is_open },
  overdue: { label: _t("Overdue"), test: (row) => row.is_overdue },
  late: { label: _t("Over target TAT"), test: (row) => row.is_completed && row.tat_days > row.target_days },
};

// Whether a test met its internal due date, apart from where it is in its lifecycle.
export function deadline(row) {
  if (row.is_overdue) {
    return { key: "overdue", label: _t("Overdue"), tone: "danger" };
  }
  if (row.is_completed) {
    return row.on_time ? { key: "on_time", label: _t("Met"), tone: "success" } : { key: "late", label: _t("Missed"), tone: "danger" };
  }
  if (row.is_open) {
    return { key: "open", label: _t("On track"), tone: "info" };
  }
  return { key: "none", label: "", tone: "muted" };
}

const formatDate = (moment) => (moment ? moment.toLocaleString(DateTime.DATE_MED) : "");
const formatDays = (days) => (days === null || days === undefined ? "" : formatFloat(days, { digits: [16, 1] }));

// Lower case without accents, so a search for "chi" finds "Chì".
function fold(text) {
  return (text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[đĐ]/g, "d").toLowerCase();
}

// The tests behind a figure: searched, filtered, sorted and paged in the browser, and exported as shown.
export class RecordsTable extends Component {
  static template = "sol_laboratory.DashboardRecordsTable";
  props = useProps({
    tests: t.array(),
    departments: t.array(),
    showCustomer: t.boolean(),
    onOpen: t.function(),
    exportName: t.string(),
    figure: t.string().optional(""),
    status: t.string().optional(""),
    department: t.number().optional(0),
    sort: t.string().optional("received"),
    periodText: t.string().optional(""),
  });

  setup() {
    this.state = proxy({
      query: "",
      figure: this.props.figure,
      status: this.props.status,
      department: this.props.department,
      receivedFrom: "",
      receivedTo: "",
      sortKey: this.props.sort,
      ascending: this.props.sort === "received",
      page: 0,
      pageSize: PAGE_SIZES[0],
    });
  }

  get pageSizes() {
    return PAGE_SIZES;
  }

  setPageSize(value) {
    this.set("pageSize", parseInt(value, 10) || PAGE_SIZES[0]);
  }

  // The full record, in a new tab so the dashboard keeps its period and filters.
  recordUrl(row) {
    return `/odoo/sample-tests/${row.id}`;
  }

  get columns() {
    const columns = [{ key: "code", label: _t("Lab code"), value: (row) => row.code, csv: (row) => row.code }];
    if (this.props.showCustomer) {
      columns.push(
        { key: "sample_name", wrap: true, label: _t("Sample"), value: (row) => row.sample_name, csv: (row) => row.sample_name },
        { key: "customer", wrap: true, label: _t("Customer"), value: (row) => row.customer, csv: (row) => row.customer },
      );
    }
    columns.push(
      { key: "parameter", wrap: true, label: _t("Parameter"), value: (row) => row.parameter, csv: (row) => row.parameter },
      { key: "department", label: _t("Department"), value: (row) => row.department, csv: (row) => row.department },
      {
        key: "received",
        label: _t("Received"),
        value: (row) => row.received?.toMillis() ?? 0,
        csv: (row) => row.received?.toISODate() ?? "",
        date: true,
      },
      {
        key: "due",
        label: _t("Due"),
        value: (row) => row.due?.toMillis() ?? 0,
        csv: (row) => row.due?.toISODate() ?? "",
        date: true,
      },
      {
        key: "approved",
        label: _t("Completed"),
        value: (row) => row.approved?.toMillis() ?? 0,
        csv: (row) => row.approved?.toISODate() ?? "",
        date: true,
      },
      {
        key: "tat",
        label: _t("TAT (days)"),
        value: (row) => row.tat_days ?? -1,
        csv: (row) => formatDays(row.tat_days),
        numeric: true,
      },
      {
        key: "days_overdue",
        label: _t("Days overdue"),
        value: (row) => row.days_overdue,
        csv: (row) => (row.is_overdue ? formatDays(row.days_overdue) : ""),
        numeric: true,
      },
      { key: "status", label: _t("Status"), value: (row) => row.status_label, csv: (row) => row.status_label },
      { key: "deadline", label: _t("Deadline"), value: (row) => deadline(row).label, csv: (row) => deadline(row).label },
    );
    return columns;
  }

  get figures() {
    return Object.entries(FIGURES).map(([key, figure]) => ({ key, label: figure.label }));
  }

  get statuses() {
    const seen = new Map();
    for (const row of this.props.tests) {
      seen.set(row.status, row.status_label);
    }
    return [...seen].map(([key, label]) => ({ key, label }));
  }

  get filtered() {
    const { query, figure, status, department, receivedFrom, receivedTo } = this.state;
    const words = fold(query).split(/\s+/).filter(Boolean);
    const from = receivedFrom ? DateTime.fromISO(receivedFrom).startOf("day") : null;
    const to = receivedTo ? DateTime.fromISO(receivedTo).plus({ days: 1 }).startOf("day") : null;
    return this.props.tests.filter((row) => {
      if (figure && !FIGURES[figure].test(row)) {
        return false;
      }
      if (status && row.status !== status) {
        return false;
      }
      if (department && (row.department_id || 0) !== department) {
        return false;
      }
      if ((from && !(row.received && row.received >= from)) || (to && !(row.received && row.received < to))) {
        return false;
      }
      const text = fold(`${row.code} ${row.sample_name} ${row.parameter} ${row.customer}`);
      return words.every((word) => text.includes(word));
    });
  }

  get sorted() {
    const column = this.columns.find((candidate) => candidate.key === this.state.sortKey) || this.columns[0];
    const direction = this.state.ascending ? 1 : -1;
    return [...this.filtered].sort((a, b) => {
      const left = column.value(a);
      const right = column.value(b);
      const order = typeof left === "string" ? left.localeCompare(right) : left - right;
      return order * direction || a.id - b.id;
    });
  }

  get pageCount() {
    return Math.max(1, Math.ceil(this.filtered.length / this.state.pageSize));
  }

  get page() {
    return Math.min(this.state.page, this.pageCount - 1);
  }

  get pageRows() {
    const start = this.page * this.state.pageSize;
    return this.sorted.slice(start, start + this.state.pageSize);
  }

  get pageLabel() {
    const total = this.filtered.length;
    if (!total) {
      return "";
    }
    const start = this.page * this.state.pageSize;
    return _t("%(from)s–%(to)s of %(total)s", {
      from: start + 1,
      to: Math.min(start + this.state.pageSize, total),
      total,
    });
  }

  get hasFilters() {
    const { query, figure, status, department, receivedFrom, receivedTo } = this.state;
    return Boolean(query || figure || status || department || receivedFrom || receivedTo);
  }

  cell(row, column) {
    if (column.date) {
      return formatDate(row[column.key]);
    }
    if (column.key === "tat") {
      return formatDays(row.tat_days);
    }
    if (column.key === "days_overdue") {
      return row.is_overdue ? formatDays(row.days_overdue) : "";
    }
    return row[column.key];
  }

  deadline(row) {
    return deadline(row);
  }

  statusTone(row) {
    return STATUS_TONES[row.status] || "muted";
  }

  set(field, value) {
    this.state[field] = value;
    this.state.page = 0;
  }

  setDepartment(value) {
    this.set("department", parseInt(value, 10) || 0);
  }

  sortBy(column) {
    if (this.state.sortKey === column.key) {
      this.state.ascending = !this.state.ascending;
    } else {
      this.state.sortKey = column.key;
      this.state.ascending = !column.numeric && !column.date;
    }
  }

  sortIcon(column) {
    return this.state.sortKey === column.key ? "expand_more" : "swap_vert";
  }

  sortClass(column) {
    return {
      o_ml_sort_active: this.state.sortKey === column.key,
      o_ml_sort_up: this.state.sortKey === column.key && this.state.ascending,
    };
  }

  ariaSort(column) {
    if (this.state.sortKey !== column.key) {
      return "none";
    }
    return this.state.ascending ? "ascending" : "descending";
  }

  clear() {
    Object.assign(this.state, {
      query: "",
      figure: "",
      status: "",
      department: 0,
      receivedFrom: "",
      receivedTo: "",
      page: 0,
    });
  }

  goTo(page) {
    this.state.page = Math.max(0, Math.min(page, this.pageCount - 1));
  }

  exportCsv() {
    const csv = toCsv(this.columns, this.sorted);
    downloadFile(csv, `${this.props.exportName}.csv`, "text/csv;charset=utf-8");
  }
}
