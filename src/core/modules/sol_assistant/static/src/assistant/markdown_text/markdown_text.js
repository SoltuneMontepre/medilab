import { Component, markup, onMounted, onPatched, onWillUnmount, signal, t, useProps } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";

import { renderMarkdown } from "../markdown";
import { plainText } from "../plain";
import { clickedRecord, openRecord, recordKey, withChips } from "../records";

// A text of a reply as Markdown, written plainly for the person, the codes and names of the records the answers gave
// shown as chips and the statuses of every record of the conversation as status chips. It is turned into HTML again
// only when its text or the records changed, so a streamed word renders only the part it is added to. A table is drawn
// as a grid only when the text is wide enough for each of its columns at its own width, measured each time it is drawn
// or the panel's width changes; otherwise as a list of its rows.
export class MarkdownText extends Component {
  static template = "sol_assistant.MarkdownText";
  props = useProps({ text: t.string(), records: t.array().optional([]), statuses: t.array().optional([]) });

  root = signal.ref();

  setup() {
    this.actionService = useService("action");
    const observer = new ResizeObserver(() => this.fitTables());
    onMounted(() => {
      this.fitTables();
      observer.observe(this.root());
    });
    onPatched(() => this.fitTables());
    onWillUnmount(() => observer.disconnect());
  }

  // Draws each table as a grid when it fits at its natural width, else as rows; a row's values stay on one line when
  // they fit on it, else each is a heading: value line.
  fitTables() {
    for (const box of this.root()?.querySelectorAll(".o_assistant_table") || []) {
      const rows = box.querySelectorAll("tbody tr");
      for (const row of rows) {
        row.classList.remove("o_assistant_table_lines");
      }
      box.classList.add("o_assistant_table_grid");
      const fits = box.querySelector("table").offsetWidth <= box.clientWidth;
      box.classList.toggle("o_assistant_table_grid", fits);
      if (fits) {
        continue;
      }
      for (const row of rows) {
        const tops = [...row.querySelectorAll(".o_assistant_table_value")].flatMap((cell) =>
          [...cell.getClientRects()].map((rect) => rect.top)
        );
        // Values on one line share its top, give or take the few pixels a chip moves them.
        row.classList.toggle("o_assistant_table_lines", Math.max(...tops) - Math.min(...tops) > 4);
      }
    }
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
    const all = event.target.closest(".o_assistant_table_all");
    if (all) {
      const box = all.closest(".o_assistant_table");
      const open = box.classList.toggle("o_assistant_table_open");
      all.dataset.all ||= all.textContent;
      all.textContent = open ? all.dataset.fewer : all.dataset.all;
      this.fitTables();
      return;
    }
    const record = clickedRecord(event);
    if (record) {
      event.preventDefault();
      openRecord(this.actionService, record);
    }
  }
}
