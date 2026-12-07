import { Component, signal, t, useEffect, useProps } from "@odoo/owl";

import { AssistantReply } from "../reply/reply";

// The messages of the open conversation, kept scrolled to the latest as the reply streams.
export class AssistantMessageList extends Component {
  static template = "sol_assistant.AssistantMessageList";
  static components = { AssistantReply };
  props = useProps({ conversation: t.object().optional(), loading: t.boolean().optional(false) });

  end = signal.ref();

  setup() {
    useEffect(() => {
      const last = this.props.conversation?.messages?.at(-1);
      const part = last?.parts?.at(-1);
      // Read so the list scrolls again when a message, a part, a step or a word is added.
      void [this.props.conversation?.messages?.length, last?.parts?.length, part?.text?.length, part?.steps?.length];
      // The list renders on the next frame; it scrolls on the one after, once the change is on the screen.
      requestAnimationFrame(() => requestAnimationFrame(() => this.end()?.scrollIntoView({ block: "end" })));
    });
  }
}
