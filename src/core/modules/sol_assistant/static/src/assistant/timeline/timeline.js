import { Component, markup, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { AssistantAction } from "../action/action";
import { escape } from "../markdown";
import { readableDate } from "../plain";
import { RecordChip } from "../record_chip/record_chip";
import { clickedRecord, openRecord, withChips } from "../records";

// The states of a change the person has not made yet.
const OPEN = ["proposed", "waiting"];
// The state a plan card's change line is drawn in, from the state the server gives it.
const CHANGE_STATES = { proposed: "pending", running: "running", done: "done", failed: "failed", skipped: "skipped" };
// The state a plan's step is drawn in, from the state the model keeps it in.
const PLAN_STATES = { pending: "pending", in_progress: "running", completed: "done" };

// What a step does while it runs, or did once it is done, with how many times.
export function stepLabel(step) {
  const label = step.state === "running" ? step.label : step.doneLabel;
  return step.count > 1 ? `${label} ×${step.count}` : label;
}

// Consecutive reads that do the same thing, as one step with a count; it runs while one of them runs. A refused step is
// left out: it is a read the person did not ask for, or a call the assistant corrects itself, and a change the person
// asked for that is refused shows on its line.
function grouped(steps) {
  const groups = [];
  for (const step of steps.filter((found) => found.state !== "refused")) {
    const last = groups.at(-1);
    if (step.kind === "read" && last?.kind === "read" && last.label === step.label && last.plan === step.plan) {
      last.count += 1;
      last.states.push(step.state);
    } else {
      const { state, ...shown } = step;
      groups.push({ ...shown, count: 1, states: [state] });
    }
  }
  return groups.map(({ states, ...group }) => ({ ...group, state: states.includes("running") ? "running" : "done" }));
}

// Labels in one line, such as "Read your tasks, looked up records ×2".
function summarized(labels) {
  return labels.map((label, index) => (index ? label.charAt(0).toLowerCase() + label.slice(1) : label)).join(", ");
}

function stepRow(step) {
  return {
    key: `step:${step.id}`,
    state: step.state,
    label: stepLabel(step),
    detail: step.detail || "",
    count: step.count,
    children: [],
  };
}

// The rows of steps: what was worked out or drafted each as its own row, reads in a row folded into one that opens to
// them.
function stepRows(steps) {
  const rows = [];
  let reads = null;
  for (const step of grouped(steps)) {
    if (step.kind !== "read") {
      reads = null;
      rows.push(stepRow(step));
    } else if (reads) {
      reads.children.push(stepRow(step));
    } else {
      reads = { key: `reads:${step.id}`, children: [stepRow(step)] };
      rows.push(reads);
    }
  }
  return rows.map((row) => {
    if (row.state) {
      return row;
    }
    if (row.children.length === 1) {
      return row.children[0];
    }
    const count = row.children.reduce((total, child) => total + child.count, 0);
    return {
      ...row,
      state: row.children.some((child) => child.state === "running") ? "running" : "done",
      label: count === 1 ? _t("Looked at 1 thing") : _t("Looked at %s things", count),
      detail: "",
    };
  });
}

// A change of a plan card: its label while it waits or runs and what it did once done, the record it changes, so two
// changes of the same kind are told apart, what it changes, the other records it made or changed, why it failed or
// was not attempted, and, while the card waits for Do it, the changes it depends on, so it can be left out.
function changeRow(line, index, open) {
  const state = CHANGE_STATES[line.state || "proposed"] || "pending";
  const changed = line.summary?.document?.model ? line.summary.document : null;
  return {
    key: `change:${index}`,
    id: line.id,
    index,
    // The places of the earlier changes it depends on, and whether the person can untick it before Do it.
    after: line.after || [],
    choosable: open && state === "pending",
    state,
    label: line.step || line.label || line.operation,
    detail: "",
    children: [],
    changes: line.summary?.changes || [],
    document: changed,
    records: (line.records || []).filter(
      (record) => !changed || record.model !== changed.model || record.id !== changed.id
    ),
    message: ["failed", "skipped"].includes(state) ? line.message || "" : "",
  };
}

// Whether a row opens to more: the rows under it, its changed values, its records or why it failed.
export function opens(row) {
  return Boolean(row.children.length || row.changes?.length || row.records?.length || row.message);
}

/**
 * A reply's timeline: the steps of its plan with the steps that ran under each, or its steps, then the changes of its
 * plan card; a header of its state, a title and how far it is; and whether it is open by default. One step with no
 * steps under it is a single line, one with steps under it is the title of those steps, and a reply without steps or
 * changes has none.
 *
 * Example: timelineOf(reply, card) -> {rows: [...], state: "running", title: "Updating the order", note: "2 of 3",
 * open: true}
 */
export function timelineOf(reply, card, leftOut = []) {
  const steps = reply.parts.flatMap((part) => part.steps || []);
  const plan = reply.plan.map((item, index) => ({
    key: `plan:${index}`,
    state: PLAN_STATES[item.state] || "pending",
    label: item.title,
    detail: "",
    // A step run before the plan was kept ticks under its first step.
    children: stepRows(steps.filter((step) => Math.max(step.plan, 0) === index)),
  }));
  const changes = (card?.actions || []).map((line, index) => changeRow(line, index, OPEN.includes(card.state)));
  const rows = [...(plan.length ? plan : stepRows(steps)), ...changes];
  if (!rows.length) {
    return null;
  }
  if (rows.length === 1 && !card && !plan.length && !rows[0].children.length) {
    return { single: rows[0] };
  }
  const counted = changes.length ? changes : plan;
  const done = counted.filter((row) => row.state === "done").length;
  const failed = changes.filter((row) => row.state === "failed").length;
  // The step that runs, inside a fold of reads or a plan's step when it is there.
  const running = rows
    .flatMap((row) => [...row.children, row])
    .find((row) => row.state === "running" && !row.children.length) || rows.find((row) => row.state === "running");
  const waiting = reply.parts.some((part) => part.action && OPEN.includes(part.action.state));
  let state = "done";
  if (failed) {
    state = "failed";
  } else if (running || reply.phase) {
    state = "running";
  } else if (card && OPEN.includes(card.state)) {
    state = "pending";
  }
  let title;
  let note = "";
  let listed = rows;
  if (state === "running") {
    // It counts the change or plan's step being made, else those done.
    const making = counted.findIndex((row) => row.state === "running") + 1 || done;
    title = (running || rows.at(-1)).label;
    note = counted.length ? _t("%(done)s of %(total)s", { done: making, total: counted.length }) : "";
  } else if (state === "pending") {
    title = card.label;
    const kept = changes.filter((row) => !leftOut.includes(row.id)).length;
    if (kept < changes.length) {
      note = _t("%(kept)s of %(total)s changes", { kept, total: changes.length });
    } else {
      note = changes.length === 1 ? _t("1 change") : _t("%s changes", changes.length);
    }
  } else if (changes.length) {
    if (done === changes.length) {
      title = done === 1 ? _t("1 change made") : _t("%s changes made", done);
    } else if (failed) {
      title = _t("%(done)s of %(total)s made, %(failed)s refused", { done, total: changes.length, failed });
    } else {
      title = _t("%(done)s of %(total)s made", { done, total: changes.length });
    }
  } else if (rows.length === 1) {
    // One row, such as the fold of reads, is the title, and the steps under it are the rows: "Looked at 2 things".
    title = rows[0].label;
    listed = rows[0].children.length ? rows[0].children : rows;
  } else {
    title = _t("%s steps", rows.length);
    note = summarized(rows.map((row) => row.label));
  }
  return { rows: listed, state, title, note, open: ["running", "pending", "failed"].includes(state) || waiting };
}

// A reply's steps and the changes of its plan card on one line of dots, under a header of its state, title and how far
// it is, which opens and closes it. It is open while the turn runs or waits for Do it and closes by itself once all is
// done; a failed change keeps it open. A row opens to the reads it folds, the values it changes, why it failed and the
// records it made. A plan card's Do it and Wait sit under its rows, and the same rows fill in as it is made.
export class AssistantTimeline extends Component {
  static template = "sol_assistant.AssistantTimeline";
  static components = { AssistantAction, RecordChip };
  props = useProps({ timeline: t.object(), reply: t.object(), card: t.object().optional() });

  setup() {
    this.assistant = useService("sol_assistant");
    this.actionService = useService("action");
    // The rows the person opened or closed, by key; a row they did not touch is open when it failed.
    this.local = proxy({ rows: {} });
    this.dots = {
      pending: { icon: "radio_button_unchecked", label: _t("Pending") },
      running: { icon: "progress_activity", label: _t("Running") },
      done: { icon: "check_circle", label: _t("Done") },
      failed: { icon: "cancel", label: _t("Failed") },
      skipped: { icon: "do_not_disturb_on", label: _t("Not attempted") },
    };
  }

  // The dot of a state, and the pending dot of a state the panel does not know, such as a new one from the server.
  dot(state) {
    const known = this.dots[state] ? state : "pending";
    return { state: known, ...this.dots[known] };
  }

  get timeline() {
    return this.props.timeline;
  }

  // Open as the person left it, kept by the reply while the page is open, else as its state wants.
  get isOpen() {
    return this.assistant.state.timelines[this.props.reply.id] ?? this.timeline.open;
  }

  toggle() {
    this.assistant.state.timelines[this.props.reply.id] = !this.isOpen;
  }

  opens(row) {
    return opens(row);
  }

  isRowOpen(row) {
    return this.local.rows[row.key] ?? row.state === "failed";
  }

  toggleRow(row) {
    this.local.rows[row.key] = !this.isRowOpen(row);
  }

  // The changes of the plan card the person unticked, which its Do it leaves out.
  get leftOut() {
    return this.assistant.state.leftOut[this.props.card?.id] || [];
  }

  isChosen(row) {
    return !this.leftOut.includes(row.id);
  }

  // Untick a change with every change that depends on it, or tick it with every change it depends on, so Do it never
  // makes a change without one it needs.
  toggleChosen(row) {
    const rows = this.timeline.rows.filter((found) => found.choosable);
    const linked = new Set([row.index]);
    const unticking = this.isChosen(row);
    let grew = true;
    while (grew) {
      grew = false;
      for (const other of rows) {
        const joins = unticking
          ? other.after.some((index) => linked.has(index))
          : rows.some((found) => linked.has(found.index) && found.after.includes(other.index));
        if (!linked.has(other.index) && joins) {
          linked.add(other.index);
          grew = true;
        }
      }
    }
    const ids = rows.filter((found) => linked.has(found.index)).map((found) => found.id);
    const left = this.leftOut.filter((id) => !ids.includes(id));
    this.assistant.state.leftOut[this.props.card.id] = unticking ? [...left, ...ids] : left;
  }

  // A changed value as the person reads it: a date in their language, and a record the conversation knows as its chip.
  readable(value) {
    if (!value) {
      return value;
    }
    const known = Object.values(this.assistant.state.current?.records || {});
    return markup(withChips(escape(readableDate(String(value))), known));
  }

  openChip(event) {
    const record = clickedRecord(event);
    if (record) {
      event.preventDefault();
      openRecord(this.actionService, record);
    }
  }
}
