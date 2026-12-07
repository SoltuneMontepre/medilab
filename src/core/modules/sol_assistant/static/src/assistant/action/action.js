import { Component, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { openRecord } from "../records";
import { readableDate } from "../plain";
import { RecordChip } from "../record_chip/record_chip";
import { timeOf } from "../times";

// A change the assistant proposes or made: what it changes, its state, Do it and Wait while the person decides, a spinner
// while it is made, then the records it created or changed as chips and when the person made it.
export class AssistantAction extends Component {
  static template = "sol_assistant.AssistantAction";
  static components = { RecordChip };
  props = useProps({ action: t.object() });

  setup() {
    this.assistant = useService("sol_assistant");
    this.actionService = useService("action");
    this.local = proxy({ busy: false });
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

  // Who made the change and when, for one the person made with Do it.
  get decided() {
    if (!this.action.decidedAt) {
      return "";
    }
    const by = this.action.state === "done" ? _t("Done by you") : _t("Tried by you");
    return `${by} · ${timeOf(this.action.decidedAt)}`;
  }

  // A changed value as the person reads it, a date in their language.
  readable(value) {
    return value ? readableDate(String(value)) : value;
  }

  get open() {
    return ["proposed", "waiting"].includes(this.action.state);
  }

  async decide(verb) {
    this.local.busy = true;
    try {
      await this.assistant.decide(this.action, verb);
    } finally {
      this.local.busy = false;
    }
  }

  openDocument() {
    openRecord(this.actionService, this.action.summary.document);
  }
}
