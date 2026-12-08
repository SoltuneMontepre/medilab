import { Component, markup, proxy, t, useEffect, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { escape } from "../markdown";
import { clickedRecord, openRecord, recordKey, withChips } from "../records";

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
// the answer as the person's next message and the turn goes on. The records to choose from are rows with a radio mark,
// the record's name and a muted detail, and an icon that opens the record without choosing it: a chip always opens. A
// question of several records has a check mark on each row instead, those the server chose ticked at first, and Use
// these sends the ticked ones as one message. The question is answered once: its answers turn off once the person
// answered or wrote something else, those they chose marked.
export class AssistantQuestion extends Component {
  static template = "sol_assistant.AssistantQuestion";
  props = useProps({ question: t.object(), reply: t.object() });

  setup() {
    this.assistant = useService("sol_assistant");
    this.actionService = useService("action");
    this.state = this.assistant.state;
    // The records ticked of a question of several, by key.
    this.local = proxy({ ticked: new Set((this.props.question.chosen || []).map(recordKey)) });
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
        ...records.map((record) => ({
          key: recordKey(record),
          record,
          label: record.name || record.code,
          // What tells the record apart from the others, as the server gave it for the person.
          detail: record.detail || "",
          text: record.name || record.code,
          records: [record],
        })),
        { key: "none", label: _t("None of these"), text: _t("None of these") },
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

  get multiple() {
    return this.question.kind === "records" && Boolean(this.question.multiple);
  }

  // The records ticked, in the question's order.
  get ticked() {
    return (this.question.records || []).filter((record) => this.local.ticked.has(recordKey(record)));
  }

  // Whether a choice shows its mark: the person's answer once answered, else, for several records, its tick.
  marked(answer) {
    if (this.answer || !this.multiple || !answer.record) {
      return this.chosen(answer);
    }
    return this.local.ticked.has(answer.key);
  }

  // The mark of a choice: a radio mark, or a check mark for a question of several records.
  markIcon(answer) {
    const marked = this.marked(answer);
    if (this.multiple && answer.record) {
      return marked ? "check_box" : "check_box_outline_blank";
    }
    return marked ? "radio_button_checked" : "radio_button_unchecked";
  }

  // Sends the ticked records as one message, their names joined.
  useTicked() {
    const records = this.ticked;
    if (!this.open || !records.length) {
      return;
    }
    this.assistant.send(records.map((record) => record.name || record.code).join(", "), [], records);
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

  get openLabel() {
    return _t("Open");
  }

  choose(answer) {
    if (!this.open) {
      return;
    }
    if (answer.focus) {
      focusComposer();
      return;
    }
    if (this.multiple && answer.record) {
      const ticked = this.local.ticked;
      if (ticked.has(answer.key)) {
        ticked.delete(answer.key);
      } else {
        ticked.add(answer.key);
      }
      return;
    }
    this.assistant.send(answer.text, [], answer.records || []);
  }

  // A chip of the question's text opens its record.
  onChip(event) {
    const clicked = clickedRecord(event);
    if (clicked) {
      event.preventDefault();
      openRecord(this.actionService, clicked);
    }
  }

  // The icon of a choice opens its record without choosing it.
  openChoice(event, record) {
    event.stopPropagation();
    openRecord(this.actionService, record);
  }
}
