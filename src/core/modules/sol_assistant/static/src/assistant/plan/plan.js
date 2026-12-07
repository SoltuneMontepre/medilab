import { Component, t, useProps } from "@odoo/owl";

// The checklist the assistant keeps for a request of several steps; the step in progress spins while the reply
// streams.
export class AssistantPlan extends Component {
  static template = "sol_assistant.AssistantPlan";
  props = useProps({ steps: t.array(), streaming: t.boolean().optional(false) });
}
