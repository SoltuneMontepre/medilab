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
    return days
      .filter((day) => day.slots.length)
      .map((day) => ({ ...day, label: this.dayLabel(day.date) }));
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
      days.at(-1)
    );
  }

  pickDay(day) {
    this.selectedDate = day.date;
    this.render();
  }

  get customTime() {
    const value = this.props.record.data.starts_at;
    const chosen = this.openDay?.slots.some((slot) => slot.start === this.chosen);
    return value && !chosen ? value.toFormat("HH:mm") : "";
  }

  get customRefused() {
    const data = this.props.record.data;
    return Boolean(data.starts_at) && !data.slot_free;
  }

  pickCustomTime(ev) {
    const day = this.openDay;
    if (!day || !ev.target.value) {
      return;
    }
    const [hour, minute] = ev.target.value.split(":").map(Number);
    const [year, month, date] = day.date.split("-").map(Number);
    const picked = this.props.record.data.starts_at || deserializeDateTime(day.slots[0].start);
    this.props.record.update({ starts_at: picked.set({ year, month, day: date, hour, minute, second: 0 }) });
  }

  pickSlot(slot) {
    this.props.record.update({ starts_at: deserializeDateTime(slot.start) });
  }
}

registry.category("fields").add("book_slot_picker", {
  component: BookSlotPicker,
  supportedTypes: ["json"],
});
