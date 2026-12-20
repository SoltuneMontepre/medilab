import { Component, markup, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { escape } from "../markdown";
import { FileChip } from "../file_chip/file_chip";
import { MarkdownText } from "../markdown_text/markdown_text";
import { isImage } from "../files";
import { clickedRecord, openRecord, recordKey, withChips } from "../records";
import { readableDate, readableTime } from "../plain";
import { RecordChip } from "../record_chip/record_chip";
import { timeOf } from "../times";

// The most lines of an order or moves of a schedule a card lists; the rest are counted.
const LISTED = 10;

// A change the assistant proposes or made: what it changes, as fields, an order's lines or a schedule's moves, its
// state, the warnings the person ticks before Do it, Do it and Wait while the person decides, a spinner while it is made,
// then the records it created or changed as chips and when the person made it. Once made it folds to one row with a tick,
// what it did and its records, which opens it. A plan card holds several changes made
// in order with one Do it: its timeline draws them, and the card draws only its warnings, its buttons, its progress and
// its confirmation under it.
export class AssistantAction extends Component {
  static template = "sol_assistant.AssistantAction";
  static components = { FileChip, MarkdownText, RecordChip };
  props = useProps({ action: t.object(), foot: t.boolean().optional(false) });

  setup() {
    this.assistant = useService("sol_assistant");
    this.actionService = useService("action");
    this.local = proxy({ busy: false, ticked: [] });
    // How a line added, changed or removed is told apart: its icon, named for those who do not see it, and a removed
    // line struck through.
    this.lineStates = {
      added: { icon: "add_circle", label: _t("Added") },
      changed: { icon: "edit", label: _t("Changed") },
      removed: { icon: "remove_circle", label: _t("Removed") },
    };
    this.moveStates = {
      safe: { label: _t("On time"), tone: "success" },
      at_risk: { label: _t("At risk"), tone: "warning" },
      conflict: { label: _t("Conflict"), tone: "danger" },
    };
    this.states = {
      proposed: { label: _t("To confirm"), tone: "text-bg-warning" },
      waiting: { label: _t("Waiting"), tone: "text-bg-secondary" },
      done: { label: _t("Done"), tone: "text-bg-success" },
      refused: { label: _t("Refused"), tone: "text-bg-danger" },
      failed: { label: _t("Failed"), tone: "text-bg-danger" },
      cancelled: { label: _t("Cancelled"), tone: "text-bg-light" },
    };
  }

  get action() {
    return this.props.action;
  }

  get state() {
    return this.states[this.action.state] || { label: this.action.state, tone: "text-bg-light" };
  }

  // Whether the card folds to one row: a change made, on its own card. A plan card's timeline folds instead.
  get collapses() {
    return !this.props.foot && this.action.state === "done";
  }

  // A change made shows as one row with a tick, what it did and its records, until the person opens it, as a
  // timeline closes once all is done; the reply keeps how they left it while the page is open.
  get collapsed() {
    return this.collapses && !this.assistant.state.timelines[`action:${this.action.id}`];
  }

  toggle() {
    const key = `action:${this.action.id}`;
    this.assistant.state.timelines[key] = !this.assistant.state.timelines[key];
  }

  // Whether a plan card's timeline shows what is being made: once a change of it runs, its row spins there, so the card
  // does not say it again under the rows.
  get ticking() {
    return this.props.foot && (this.action.actions || []).some((line) => line.state && line.state !== "proposed");
  }

  // What the card shows while it is made: the running change's label, else the card's own.
  get runningLabel() {
    const changes = this.action.actions || [];
    const running = changes.find((line) => line.state === "running");
    return (
      running?.running_label ||
      running?.step ||
      this.action.running_label ||
      (changes.length ? _t("Making the changes") : _t("Making the change"))
    );
  }

  // Who made the change and when, for one the person made with Do it.
  get decided() {
    if (!this.action.decidedAt) {
      return "";
    }
    const by = this.action.state === "done" ? _t("Done by you") : _t("Tried by you");
    return `${by} · ${timeOf(this.action.decidedAt)}`;
  }

  // A changed value as the person reads it: a date in their language, and a record the conversation knows, such as
  // the person a task goes to, as its chip.
  readable(value) {
    if (!value) {
      return value;
    }
    const known = Object.values(this.assistant.state.current?.records || {});
    return markup(withChips(escape(readableDate(String(value))), known));
  }

  // The records of the conversation, which the confirmation names as chips.
  get known() {
    return Object.values(this.assistant.state.current?.records || {});
  }

  // The records the action created or changed that its changed values do not already show as chips, so the card names
  // each record once.
  get listedRecords() {
    const named = new Set();
    for (const item of this.action.summary?.changes || []) {
      for (const value of [item.before, item.after]) {
        const holder = document.createElement("div");
        holder.innerHTML = String(this.readable(value) || "");
        for (const chip of holder.querySelectorAll(".o_assistant_chip")) {
          named.add(`${chip.dataset.model}:${chip.dataset.id}`);
        }
      }
    }
    return (this.action.records || []).filter((record) => !named.has(recordKey(record)));
  }

  // The first items of a list and how many more there are, as the person reads it.
  listed(items) {
    const shown = (items || []).slice(0, LISTED);
    const rest = (items || []).length - shown.length;
    return { shown, more: rest > 0 ? _t("and %s more", rest) : "" };
  }

  // The files to attach, the images first as thumbnails, then the documents as chips.
  get files() {
    const files = this.action.summary?.files || [];
    return { images: files.filter((file) => isImage(file)), documents: files.filter((file) => !isImage(file)) };
  }

  get lines() {
    return this.listed(this.action.summary?.lines);
  }

  get moves() {
    return this.listed(this.action.summary?.moves);
  }

  // A slot as the person reads it: its start, and its end's time, or its end's day too when it ends on another day.
  period(slot) {
    if (!slot?.start) {
      return "";
    }
    const start = readableDate(slot.start);
    if (!slot.end) {
      return start;
    }
    const sameDay = slot.end.slice(0, 10) === slot.start.slice(0, 10);
    return `${start} – ${(sameDay && readableTime(slot.end)) || readableDate(slot.end)}`;
  }

  // Whether every warning that asks to be ticked is ticked.
  get acknowledged() {
    const warnings = this.action.summary?.warnings || [];
    return warnings.every((warning, index) => !warning.acknowledge || this.local.ticked.includes(index));
  }

  tick(index) {
    const at = this.local.ticked.indexOf(index);
    if (at === -1) {
      this.local.ticked.push(index);
    } else {
      this.local.ticked.splice(at, 1);
    }
  }

  openChip(event) {
    const record = clickedRecord(event);
    if (record) {
      event.preventDefault();
      openRecord(this.actionService, record);
    }
  }

  get open() {
    return ["proposed", "waiting"].includes(this.action.state);
  }

  // Whether Do it has something to make: on a plan card, a change the person kept ticked.
  get chosen() {
    const chosen = this.assistant.chosenOf(this.action);
    return !chosen || chosen.length > 0;
  }

  async decide(verb) {
    this.local.busy = true;
    try {
      await this.assistant.decide(this.action, verb, [...this.local.ticked].sort((a, b) => a - b));
    } finally {
      this.local.busy = false;
    }
  }

  openDocument() {
    openRecord(this.actionService, this.action.summary.document);
  }
}
