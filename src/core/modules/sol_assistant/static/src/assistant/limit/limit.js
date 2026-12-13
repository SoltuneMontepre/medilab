import { Component, onWillUnmount, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { formatInteger } from "@web/views/fields/formatters";

import { timeOf } from "../times";

// The states of a request for more that an administrator decided.
const DECIDED = ["granted", "declined"];

// A daily limit of the assistant, as a block of the conversation when a turn reaches it, with MediLab's sentence, or
// as the popover of the meter in the message box, with what the person used of their limit and when their count
// starts again. For the person's own limit, it asks an administrator for more with a one-line reason, says the request
// is waiting once asked, and says once how it was decided. The laboratory's limit is raised by an administrator only.
export class AssistantLimit extends Component {
  static template = "sol_assistant.AssistantLimit";
  props = useProps({ limit: t.object().optional(), close: t.function().optional() });

  setup() {
    this.assistant = useService("sol_assistant");
    this.local = proxy({ asking: false, reason: "", sending: false });
    // The popover shows how a request was decided once: once it closes on it, that request is seen.
    if (!this.props.limit) {
      onWillUnmount(() => {
        if (DECIDED.includes(this.request?.state)) {
          this.assistant.seeLimitRequest(this.request.id);
        }
      });
    }
  }

  get usage() {
    return this.assistant.state.usage || {};
  }

  // The request for more as it is now: a request the person made or an administrator decided after the turn shows.
  get request() {
    return this.usage.request || this.props.limit?.request || null;
  }

  get personal() {
    return !this.props.limit || this.props.limit.scope === "person";
  }

  get canRequest() {
    return this.personal && Boolean(this.usage.can_request ?? this.props.limit?.can_request);
  }

  // The popover's lines: what the person used of their limit, and when their count starts again.
  get lines() {
    const { used, limit, person, resets_at: resetsAt } = this.usage;
    const lines = [];
    if (used != null && limit) {
      lines.push(_t("You used %(used)s of %(limit)s tokens today.", { used: formatInteger(used), limit: formatInteger(limit) }));
    } else if (person != null) {
      lines.push(_t("You used %s of your daily limit of the assistant.", `${person}%`));
    }
    if (resetsAt) {
      lines.push(_t("Your count starts again at %s.", timeOf(resetsAt)));
    }
    return lines;
  }

  get outcome() {
    const request = this.request;
    if (!this.props.limit && this.assistant.seenLimitRequest(request?.id)) {
      return "";
    }
    if (request?.state === "granted") {
      return _t("An administrator gave you more for today.");
    }
    if (request?.state === "declined") {
      return _t("An administrator declined your request for more.");
    }
    return "";
  }

  async ask() {
    const reason = this.local.reason.trim();
    if (!reason || this.local.sending) {
      return;
    }
    this.local.sending = true;
    try {
      await this.assistant.requestMore(reason);
      this.local.asking = false;
      this.local.reason = "";
    } finally {
      this.local.sending = false;
    }
  }

  onKey(event) {
    if (event.key === "Enter") {
      event.preventDefault();
      this.ask();
    } else if (event.key === "Escape") {
      event.stopPropagation();
      this.local.asking = false;
    }
  }
}
