import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

// Odoo saves the form when the browser tab is hidden, and reads the record to do so; while the record is still
// loading there is nothing to save, so the tab can be hidden or shown without an error.
patch(FormController.prototype, {
  async beforeVisibilityChange() {
    if (!this.model.root) {
      return;
    }
    return super.beforeVisibilityChange(...arguments);
  },
});
