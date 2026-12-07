import { Component, markup, t, useProps } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";

import { renderMarkdown } from "../markdown";
import { plainText } from "../plain";
import { clickedRecord, openRecord, recordKey, withChips } from "../records";

// A text of a reply as Markdown, written plainly for the person, the codes and names of the records the answers gave
// shown as chips and the statuses of every record of the conversation as status chips. It is turned into HTML again
// only when its text or the records changed, so a streamed word renders only the part it is added to.
export class MarkdownText extends Component {
  static template = "sol_assistant.MarkdownText";
  props = useProps({ text: t.string(), records: t.array().optional([]), statuses: t.array().optional([]) });

  setup() {
    this.actionService = useService("action");
  }

  get html() {
    const key = `${this.props.records.map(recordKey).join(",")}:${this.props.statuses.map((record) => record.status).join(",")}:${this.props.text}`;
    if (key !== this.renderedKey) {
      this.renderedKey = key;
      this.renderedHtml = markup(
        withChips(String(renderMarkdown(plainText(this.props.text))), this.props.records, this.props.statuses),
      );
    }
    return this.renderedHtml;
  }

  open(event) {
    const record = clickedRecord(event);
    if (record) {
      event.preventDefault();
      openRecord(this.actionService, record);
    }
  }
}
