import { Component } from "@odoo/owl";

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

import { AssistantComposer } from "../composer/composer";
import { AssistantHistory } from "../history/history";
import { AssistantMessageList } from "../message_list/message_list";

// The assistant beside the current screen: the conversation or the history, a new conversation and the message box.
export class AssistantPanel extends Component {
  static template = "sol_assistant.AssistantPanel";
  static components = { AssistantComposer, AssistantHistory, AssistantMessageList };

  setup() {
    this.assistant = useService("sol_assistant");
  }

  get state() {
    return this.assistant.state;
  }

  async showHistory() {
    this.state.showHistory = !this.state.showHistory;
    if (this.state.showHistory) {
      await Promise.all([this.assistant.loadConversations(), this.assistant.loadWaiting()]);
    }
  }
}

registry.category("main_components").add("sol_assistant.panel", { Component: AssistantPanel });
