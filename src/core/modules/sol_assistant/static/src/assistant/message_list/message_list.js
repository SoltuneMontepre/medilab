import { Component, onMounted, onWillUnmount, signal, t, useEffect, useProps } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";

import { FileChip } from "../file_chip/file_chip";
import { chipMarkup, clickedRecord, openRecord } from "../records";
import { AssistantReply, showsAnything } from "../reply/reply";
import { timeOf } from "../times";

// How near the end of the list, in pixels, the person reads the latest message.
const NEAR_END = 32;

function holdsAction(reply, actionId) {
  return Boolean(reply?.parts?.some((part) => part.action?.id === actionId));
}

// The messages of the open conversation, scrolled to the latest when a message is added, and kept there as the reply
// streams and its cards, steps and images grow, unless the person scrolled up to read.
export class AssistantMessageList extends Component {
  static template = "sol_assistant.AssistantMessageList";
  static components = { AssistantReply, FileChip };
  props = useProps({ conversation: t.object().optional(), loading: t.boolean().optional(false) });

  end = signal.ref();
  list = signal.ref();
  timeOf = timeOf;

  setup() {
    this.actionService = useService("action");
    this.assistant = useService("sol_assistant");
    // Whether the person reads the end of the list, which it then keeps in view.
    this.atEnd = true;
    useEffect(() => {
      // Read so the list scrolls to its end when a message is added or another conversation opens.
      void [this.props.conversation?.id, this.props.conversation?.messages?.length];
      this.atEnd = true;
      this.scrollToEnd();
    });
    // Anything drawn or loaded in the list, such as a card, a step, a word or an image, keeps its end in view.
    const grown = () => {
      if (this.atEnd) {
        this.scrollToEnd();
      }
    };
    const observer = new MutationObserver(grown);
    onMounted(() => {
      observer.observe(this.list(), { childList: true, subtree: true, characterData: true });
      this.list().addEventListener("load", grown, true);
    });
    onWillUnmount(() => {
      observer.disconnect();
      this.list()?.removeEventListener("load", grown, true);
    });
  }

  // The list renders on the next frame; it scrolls on the one after, once the change is on the screen.
  scrollToEnd() {
    requestAnimationFrame(() => requestAnimationFrame(() => this.end()?.scrollIntoView({ block: "end" })));
  }

  onScroll() {
    const list = this.list();
    this.atEnd = list.scrollHeight - list.scrollTop - list.clientHeight < NEAR_END;
  }

  // A person's text, unless it only names the one record it carries, as a record chosen in a question does.
  textOf(message) {
    const [record, other] = message.records || [];
    const named = record && !other && [record.name, record.code].includes(message.text);
    return named ? "" : message.text;
  }

  chip(record) {
    return chipMarkup(record);
  }

  // A message that names records, such as the one the person chose, shows them as chips, which open them.
  onChip(event) {
    const clicked = clickedRecord(event);
    if (clicked) {
      event.preventDefault();
      openRecord(this.actionService, clicked);
    }
  }

  // The records the conversation's answers and actions gave, which its texts show as chips.
  get records() {
    return Object.values(this.props.conversation?.records || {});
  }

  // The messages as shown. The person's message of a Do it is left out, its card shows it; the reply that goes on after
  // it reads as the end of the reply that showed the card, which then shows no time of its own. A reply that shows
  // nothing is left out.
  get entries() {
    const messages = this.props.loading ? [] : this.props.conversation?.messages || [];
    const entries = [];
    messages.forEach((message, index) => {
      if (message.action || (message.role === "assistant" && !showsAnything(message))) {
        return;
      }
      const before = messages[index - 1];
      const after = messages[index + 1];
      const continued = Boolean(before?.action) && holdsAction(messages[index - 2], before.action);
      entries.push({
        message,
        continued,
        shown: continued ? before.decided?.records || [] : [],
        timed: !(after?.action && holdsAction(message, after.action)),
      });
    });
    return entries;
  }
}
