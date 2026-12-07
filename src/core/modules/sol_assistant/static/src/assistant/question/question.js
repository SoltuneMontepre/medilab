import { Component, markup, t, useEffect, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { escape } from "../markdown";
import { chipMarkup, clickedRecord, openRecord, recordKey, withChips } from "../records";

const { DateTime } = luxon;

export function focusComposer() {
  document.querySelector(".o_assistant_input")?.focus();
}

// The quick picks of a date the assistant asks for.
function datePicks() {
  const today = DateTime.now().startOf("day");
  return [
    [_t("Today"), today],
    [_t("Tomorrow"), today.plus({ days: 1 })],
    [_t("Next Monday"), today.plus({ weeks: 1 }).startOf("week")],
  ].map(([label, day]) => ({ key: label, label, text: `${label} (${day.toLocaleString(DateTime.DATE_MED)})` }));
}

// A question the assistant asks, with its answers: Yes and No, the records to choose from with None of these, the
// values with Something else, or, for a value to write, the message box focused and quick picks of a date. A click sends
// the answer as the person's next message and the turn goes on. The question is answered once: its answers turn off once
// the person answered or wrote something else, the one they chose marked, and then its chips open their records.
export class AssistantQuestion extends Component {
  static template = "sol_assistant.AssistantQuestion";
  props = useProps({ question: t.object(), reply: t.object() });

  setup() {
    this.assistant = useService("sol_assistant");
    this.actionService = useService("action");
    this.state = this.assistant.state;
    useEffect(() => {
      if (this.open && this.props.question.kind === "value") {
        requestAnimationFrame(focusComposer);
      }
    });
  }

  get question() {
    return this.props.question;
  }

  // The person's message after the reply, which answers the question.
  get answer() {
    const messages = this.state.current?.messages || [];
    const index = messages.findIndex((message) => message.id === this.props.reply.id);
    return index === -1 ? null : messages.slice(index + 1).find((message) => message.role === "person") || null;
  }

  get open() {
    const messages = this.state.current?.messages || [];
    return !this.answer && !this.state.sending && messages.at(-1)?.id === this.props.reply.id;
  }

  get text() {
    return this.question.text ? markup(withChips(escape(this.question.text), this.question.records || [])) : "";
  }

  get answers() {
    const { kind, records = [], options = [], value } = this.question;
    if (kind === "yes_no") {
      const record = records[0];
      return [
        {
          key: "yes",
          label: _t("Yes"),
          primary: true,
          text: record ? record.name || record.code : _t("Yes"),
          records: record ? [record] : [],
        },
        { key: "no", label: _t("No"), text: _t("No") },
      ];
    }
    if (kind === "records") {
      return [
        ...records.map((record) => ({ key: recordKey(record), record, text: record.name || record.code, records: [record] })),
        { key: "none", label: _t("None of these"), text: _t("None of these"), link: true },
      ];
    }
    if (kind === "values") {
      return [
        ...options.map((option) => ({ key: option, label: option, text: option })),
        { key: "else", label: _t("Something else"), focus: true, link: true },
      ];
    }
    return value === "date" ? datePicks() : [];
  }

  // Whether the person's answer was this one: the record they chose, or the words of the button.
  chosen(answer) {
    const given = this.answer;
    if (!given) {
      return false;
    }
    if (given.records?.length) {
      return Boolean(answer.records?.length) && given.records.some((record) => recordKey(record) === recordKey(answer.records[0]));
    }
    return Boolean(answer.text) && !answer.records?.length && given.text === answer.text;
  }

  chip(record) {
    return chipMarkup(record);
  }

  choose(answer) {
    if (!this.open) {
      return;
    }
    if (answer.focus) {
      focusComposer();
      return;
    }
    this.assistant.send(answer.text, [], answer.records || []);
  }

  // A chip answers while the question is open, and opens its record afterwards.
  onChip(event) {
    const clicked = clickedRecord(event);
    if (!clicked) {
      return;
    }
    event.preventDefault();
    const answer = this.answers.find((found) => found.record && recordKey(found.record) === recordKey(clicked));
    if (this.open && answer) {
      this.choose(answer);
    } else {
      openRecord(this.actionService, clicked);
    }
  }
}
