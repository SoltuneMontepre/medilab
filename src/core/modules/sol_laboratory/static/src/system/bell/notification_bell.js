import { Component, proxy, useEffect } from "@odoo/owl";

import { useDiscussSystray } from "@mail/utils/common/hooks";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { localization } from "@web/core/l10n/localization";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

// The bell of the top bar: the person's unread notices, kept apart from their chats, with the newest listed.
export class NotificationBell extends Component {
  static components = { Dropdown };
  static template = "sol_laboratory.NotificationBell";

  setup() {
    this.store = useService("mail.store");
    this.orm = useService("orm");
    this.action = useService("action");
    this.dropdown = useDropdownState();
    this.discussSystray = useDiscussSystray(this.dropdown);
    this.state = proxy({ notices: [], loaded: false });
    // The bell is where notices are read: Odoo's notifications tab leaves the chat menu and its counter, and stays
    // reachable through See all.
    useEffect(() => {
      const tab = this.store.messagingMenu?.notificationTab;
      if (tab?.appWide) {
        tab.appWide = false;
      }
    });
  }

  get counter() {
    return this.store.messagingMenu?.notificationTab?.counter ?? 0;
  }

  async load() {
    const notices = await this.orm.silent.call("mail.notification", "get_bell_notices");
    this.state.notices = notices.map((notice) => ({
      ...notice,
      when: notice.date ? formatDateTime(deserializeDateTime(notice.date), { format: localization.dateTimeFormat.replace(/:ss/, "") }) : "",
    }));
    this.state.loaded = true;
  }

  async open(notice) {
    this.dropdown.close();
    const action = await this.orm.call("mail.notification", "open_bell_notice", [[notice.id]]);
    if (action) {
      await this.action.doAction(action);
    }
  }

  async markAllRead() {
    await this.store.markNeedactionMessagesAsRead();
    for (const notice of this.state.notices) {
      notice.unread = false;
    }
  }

  seeAll() {
    this.dropdown.close();
    this.action.doAction("mail.action_discuss", {
      additionalContext: { active_id: "discuss.tab_notification" },
      clearBreadcrumbs: true,
    });
  }
}

registry.category("systray").add("sol_laboratory.notification_bell", { Component: NotificationBell }, { sequence: 26 });
