import { onMounted, onPatched, onWillUnmount } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { CalendarController } from "@web/views/calendar/calendar_controller";
import { FormController } from "@web/views/form/form_controller";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ListController } from "@web/views/list/list_controller";

// The most records of a list the page tag offers.
export const PAGE_RECORDS = 20;

// Tell the panel what the main screen shows, after each render, and that it shows nothing once the screen closes. A
// view in a dialog is not the main screen.
function usePage(component, read) {
  if (component.env.inDialog) {
    return;
  }
  const assistant = useService("sol_assistant");
  const owner = {};
  const show = () => assistant.showPage(owner, read());
  onMounted(show);
  onPatched(show);
  onWillUnmount(() => assistant.showPage(owner, null));
}

// Let the panel reload the main screen's view after a change it made: a form by its record, any other view by its
// document type.
function useReloadable(component, view) {
  if (component.env.inDialog) {
    return;
  }
  const assistant = useService("sol_assistant");
  onMounted(() => assistant.addView(view));
  onWillUnmount(() => assistant.removeView(view));
}

// A form: its record, once saved.
patch(FormController.prototype, {
  setup() {
    super.setup(...arguments);
    useReloadable(this, { model: this.props.resModel, form: () => this.model.root });
    usePage(this, () => {
      const root = this.model.root;
      return { model: this.props.resModel, ids: root && !root.isNew && root.resId ? [root.resId] : [] };
    });
  },
});

// A list: the records selected on it.
patch(ListController.prototype, {
  setup() {
    super.setup(...arguments);
    useReloadable(this, { model: this.props.resModel, load: () => this.model.load() });
    usePage(this, () => ({
      model: this.props.resModel,
      ids: (this.model.root?.selection || []).map((record) => record.resId).filter(Boolean).slice(0, PAGE_RECORDS),
    }));
  },
});

patch(KanbanController.prototype, {
  setup() {
    super.setup(...arguments);
    useReloadable(this, { model: this.props.resModel, load: () => this.model.load() });
  },
});

patch(CalendarController.prototype, {
  setup() {
    super.setup(...arguments);
    useReloadable(this, { model: this.props.resModel, load: () => this.model.load() });
  },
});
