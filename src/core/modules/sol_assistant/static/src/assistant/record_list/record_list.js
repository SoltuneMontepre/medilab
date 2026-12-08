import { Component, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";

import { RecordChip } from "../record_chip/record_chip";
import { recordKey, toneOf } from "../records";

// The records shown before Show all.
const SHOWN = 8;

// The records of an answer's list, each as its chip with its flag as a badge in its tone and its facts on a line under
// it, each as its label and value. Past 8 records the rest open with Show all.
export class AssistantRecordList extends Component {
  static template = "sol_assistant.AssistantRecordList";
  static components = { RecordChip };
  props = useProps({ records: t.array() });

  setup() {
    this.local = proxy({ all: false });
    this.recordKey = recordKey;
    this.toneOf = toneOf;
  }

  get shown() {
    return this.local.all ? this.props.records : this.props.records.slice(0, SHOWN);
  }

  get more() {
    return this.props.records.length > SHOWN;
  }

  get toggle() {
    return this.local.all ? _t("Show fewer") : _t("Show all %s", this.props.records.length);
  }
}
