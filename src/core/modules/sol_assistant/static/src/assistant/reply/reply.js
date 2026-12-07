import { Component, t, useProps } from "@odoo/owl";

import { AssistantAction } from "../action/action";
import { MarkdownText } from "../markdown_text/markdown_text";
import { AssistantPlan } from "../plan/plan";

// The assistant's reply to a message: its plan, its texts, the steps it ran and the changes it proposed in order, and its state while it
// streams.
export class AssistantReply extends Component {
  static template = "sol_assistant.AssistantReply";
  static components = { AssistantAction, AssistantPlan, MarkdownText };
  props = useProps({ reply: t.object(), records: t.array().optional([]) });
}
