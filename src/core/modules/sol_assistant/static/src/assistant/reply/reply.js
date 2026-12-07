import { Component, t, useProps } from "@odoo/owl";

import { MarkdownText } from "../markdown_text/markdown_text";
import { AssistantPlan } from "../plan/plan";

// The assistant's reply to a message: its plan, its texts and the steps it ran in order, and its state while it
// streams.
export class AssistantReply extends Component {
  static template = "sol_assistant.AssistantReply";
  static components = { AssistantPlan, MarkdownText };
  props = useProps({ reply: t.object() });
}
