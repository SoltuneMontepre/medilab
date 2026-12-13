import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

// The user menu's Notification Preferences, below My Preferences: each person's own choice of channels per event.
function notificationPreferencesItem() {
    const action = useService("action");
    return {
        type: "item",
        id: "medilab_notification_preferences",
        description: _t("Notification Preferences"),
        callback: () => action.doAction("sol_laboratory.action_medilab_notification_preference"),
        sequence: 56,
    };
}

registry.category("user_menuitems").add("medilab_notification_preferences", notificationPreferencesItem);
