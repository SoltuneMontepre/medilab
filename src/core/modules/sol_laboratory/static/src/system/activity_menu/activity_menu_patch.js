import { ActivityMenu } from "@mail/core/web/activity_menu";
import { patch } from "@web/core/utils/patch";

// The tasks group of the activities menu opens the person's task list, since tasks are not Odoo activities.
patch(ActivityMenu.prototype, {
  openActivityGroup(group, filter = "all", newWindow) {
    if (!group.is_medilab_task) {
      return super.openActivityGroup(...arguments);
    }
    this.dropdown.close();
    return this.action.doAction("sol_laboratory.action_medilab_task_mine", { newWindow, clearBreadcrumbs: true });
  },
});
