import { Component, proxy } from "@odoo/owl";

import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

// The waiting changes listed before the rest are shown on request.
const WAITING_SHOWN = 5;

// The person's conversations, with search, rename and delete.
export class AssistantHistory extends Component {
  static template = "sol_assistant.AssistantHistory";

  setup() {
    this.assistant = useService("sol_assistant");
    this.dialog = useService("dialog");
    this.action = useService("action");
    this.local = proxy({ renaming: null, title: "", allWaiting: false });
  }

  get waiting() {
    const items = this.state.waiting;
    const shown = this.local.allWaiting ? items : items.slice(0, WAITING_SHOWN);
    const more = items.length - shown.length;
    return { shown, more: more ? _t("Show %s more", more) : "" };
  }

  get state() {
    return this.assistant.state;
  }

  async search(event) {
    this.state.query = event.target.value;
    await this.assistant.loadConversations();
  }

  startRename(conversation) {
    this.local.renaming = conversation.id;
    this.local.title = conversation.title;
  }

  async rename(conversation) {
    await this.assistant.rename(conversation, this.local.title);
    this.local.renaming = null;
  }

  onRenameKey(event, conversation) {
    if (event.key === "Enter") {
      this.rename(conversation);
    } else if (event.key === "Escape") {
      this.local.renaming = null;
    }
  }

  remove(conversation) {
    this.dialog.add(ConfirmationDialog, {
      body: _t("Delete the conversation “%s”? It cannot be brought back.", conversation.title),
      confirmLabel: _t("Delete"),
      confirm: () => this.assistant.remove(conversation),
      cancel: () => {},
    });
  }

  // The log of what the assistant did for the person, in the main screen beside the panel.
  openLog() {
    return this.action.doAction("sol_assistant.action_medilab_assistant_action", {
      additionalContext: { search_default_my_actions: 1 },
    });
  }
}
