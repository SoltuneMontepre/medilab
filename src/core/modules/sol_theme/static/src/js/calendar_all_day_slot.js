import { patch } from "@web/core/utils/patch";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";

// Drop the all-day row from calendars whose records can never be all-day.
patch(CalendarCommonRenderer.prototype, {
  get options() {
    return { ...super.options, allDaySlot: Boolean(this.props.model.hasAllDaySlot) };
  },
});
