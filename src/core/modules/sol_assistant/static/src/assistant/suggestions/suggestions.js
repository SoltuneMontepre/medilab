import { Component, markup, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { escape } from "../markdown";
import { chipHtml, chipMarkup, clickedRecord, openRecord } from "../records";

// The records closest to a name or code the assistant could not tell, as a question: one is asked with Yes and No,
// several are given to choose from, with None of these. Choosing one goes on with the turn as if the person had written
// its name, naming the record; the question is answered once, and in an earlier reply its chips open their records.
export class AssistantSuggestions extends Component {
  static template = "sol_assistant.AssistantSuggestions";
  props = useProps({ suggestion: t.object(), reply: t.object() });

  setup() {
    this.assistant = useService("sol_assistant");
    this.actionService = useService("action");
    this.state = this.assistant.state;
    this.local = proxy({ answered: false });
  }

  get records() {
    return this.props.suggestion.records;
  }

  get open() {
    const messages = this.state.current?.messages || [];
    return !this.local.answered && !this.state.sending && messages.at(-1)?.id === this.props.reply.id;
  }

  // The question, with the text the person wrote in bold or the one record as its chip.
  get question() {
    if (this.records.length === 1) {
      return markup(escape(_t("Did you mean %s?")).replace("%s", chipHtml(this.records[0])));
    }
    const text = `<strong>${escape(this.props.suggestion.text)}</strong>`;
    return markup(escape(_t("I couldn't find %s. Did you mean:")).replace("%s", text));
  }

  chip(record) {
    return chipMarkup(record);
  }

  // A chip chooses its record while the question is open, and opens it afterwards.
  onChip(event) {
    const clicked = clickedRecord(event);
    if (!clicked) {
      return;
    }
    event.preventDefault();
    const record = this.records.find((found) => found.model === clicked.model && found.id === clicked.id);
    if (this.open && record) {
      this.choose(record);
    } else {
      openRecord(this.actionService, clicked);
    }
  }

  choose(record) {
    this.local.answered = true;
    this.assistant.send(record.name || record.code, [], [record]);
  }

  // The person says more in the composer.
  none() {
    this.local.answered = true;
    document.querySelector(".o_assistant_input")?.focus();
  }
}
