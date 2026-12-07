import { Component, t, useProps } from "@odoo/owl";

// What a step does while it runs, or did once it is done, with how many times.
export function stepLabel(step) {
  const label = step.state === "running" ? step.label : step.doneLabel;
  return step.count > 1 ? `${label} ×${step.count}` : label;
}

// The checklist the assistant keeps for a request of several steps, each with the steps that ran while it was in
// progress ticked under it; the step in progress spins while the reply streams.
export class AssistantPlan extends Component {
  static template = "sol_assistant.AssistantPlan";
  props = useProps({ steps: t.array(), streaming: t.boolean().optional(false) });

  stepLabel(step) {
    return stepLabel(step);
  }
}
