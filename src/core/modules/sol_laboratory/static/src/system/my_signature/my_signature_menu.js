import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

// The user menu's My Signature, below My Preferences.
function mySignatureItem() {
    const action = useService("action");
    return {
        type: "item",
        id: "medilab_my_signature",
        description: _t("My Signature"),
        callback: () => action.doAction("sol_laboratory.action_medilab_my_signature"),
        sequence: 55,
    };
}

registry.category("user_menuitems").add("medilab_my_signature", mySignatureItem);
