import { Component, t, useProps } from "@odoo/owl";

import { renderMarkdown } from "../markdown";

// A text of a reply as Markdown. It is turned into HTML again only when its text changed, so a streamed word renders
// only the part it is added to.
export class MarkdownText extends Component {
  static template = "sol_assistant.MarkdownText";
  props = useProps({ text: t.string(), streaming: t.boolean().optional(false) });

  get html() {
    if (this.props.text !== this.renderedText) {
      this.renderedText = this.props.text;
      this.renderedHtml = renderMarkdown(this.props.text);
    }
    return this.renderedHtml;
  }
}
