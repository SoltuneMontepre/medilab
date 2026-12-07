import { Component, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { openRecord } from "../records";
import { RecordChip } from "../record_chip/record_chip";

// A change the assistant proposes or made: what it changes, its state, Do it and Wait while the person decides, a spinner
// while it is made, then the records it created or changed as chips.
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
