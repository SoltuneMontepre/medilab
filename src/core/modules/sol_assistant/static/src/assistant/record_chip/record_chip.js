import { Component, t, useProps } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";

import { chipMarkup, openRecord } from "../records";

// A record as a chip, which opens it in the main screen.
export class RecordChip extends Component {
  static template = "sol_assistant.RecordChip";
  props = useProps({ record: t.object() });

  setup() {
    this.actionService = useService("action");
  }

  get html() {
    return chipMarkup(this.props.record);
  }

  open(event) {
    event.preventDefault();
    openRecord(this.actionService, this.props.record);
  }
}
