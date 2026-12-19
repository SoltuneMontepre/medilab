import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { deserializeDateTime, serializeDateTime } from "@web/core/l10n/dates";

// A seven-day calendar of the free starts of a machine; a day shows its free times as buttons, and the chosen one is
// written to the record's measurement start.
export class BookSlotPicker extends Component {
  static template = "sol_laboratory.BookSlotPicker";

  props = useProps({ ...standardFieldProps });

  setup() {
    this.selectedDate = null;
  }

  get days() {
    const days = this.props.record.data[this.props.name]?.days ?? [];
    return days.map((day) => ({ ...day, label: this.dayLabel(day.date) }));
  }

  dayLabel(date) {
    const parsed = new Date(`${date}T00:00:00`);
    return {
      weekday: parsed.toLocaleDateString(undefined, { weekday: "short" }),
      number: parsed.getDate(),
    };
  }

  get chosen() {
    const value = this.props.record.data.starts_at;
    return value ? serializeDateTime(value) : "";
  }

  get openDay() {
    const days = this.days;
    const chosen = days.find((day) => day.slots.some((slot) => slot.start === this.chosen));
    return (
      days.find((day) => day.date === this.selectedDate) ??
      chosen ??
      [...days].reverse().find((day) => day.slots.length) ??
      days.at(-1)
    );
  }

  pickDay(day) {
    this.selectedDate = day.date;
    this.render();
  }

  pickSlot(slot) {
    this.props.record.update({ starts_at: deserializeDateTime(slot.start) });
  }
}

registry.category("fields").add("book_slot_picker", {
  component: BookSlotPicker,
  supportedTypes: ["json"],
});
