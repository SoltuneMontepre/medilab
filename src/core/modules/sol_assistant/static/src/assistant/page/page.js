import { onMounted, onPatched, onWillUnmount } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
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

// A form: its record, once saved.
patch(FormController.prototype, {
  setup() {
    super.setup(...arguments);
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
    usePage(this, () => ({
      model: this.props.resModel,
      ids: (this.model.root?.selection || []).map((record) => record.resId).filter(Boolean).slice(0, PAGE_RECORDS),
    }));
  },
});
