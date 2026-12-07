import { Component } from "@odoo/owl";

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

// The systray button that opens and closes the assistant's panel.
export class AssistantSystray extends Component {
  static template = "sol_assistant.AssistantSystray";

  setup() {
    this.assistant = useService("sol_assistant");
  }
}

// The assistant is hidden while it is not set up, except from administrators, whom the panel tells so.
if (session.assistant?.available || session.assistant?.administrator) {
  registry.category("systray").add("sol_assistant.systray", { Component: AssistantSystray }, { sequence: 27 });
}
