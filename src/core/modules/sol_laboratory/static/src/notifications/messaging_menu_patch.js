import { MessagingMenuInDropdown } from "@mail/core/web/messaging_menu_in_dropdown";
import { useEffect } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";

// Open the top-bar Messages popover on the Notifications tab first so users see system alerts immediately.
patch(MessagingMenuInDropdown.prototype, {
  setup() {
    super.setup(...arguments);
    let initialized = false;
    useEffect(() => {
      if (!this.dropdown.isOpen || initialized) {
        return;
      }
      const tab = this.store.messagingMenu?.notificationTab;
      if (tab?.canBeShown) {
        this.store.messagingMenuSystrayState.selectTab(tab);
        initialized = true;
      }
    });
  },
});
