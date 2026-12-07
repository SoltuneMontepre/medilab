import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

// The web client tells only through this service that subscribing to web push failed, such as in a browser without a
// push service. Notifications still reach the inbox, so the reason goes to the console instead of a sticky toast over
// the navbar on every page.
patch(WebClient.prototype, {
    setup() {
        super.setup();
        this.notification = {
            add: (message) => {
                console.warn("Push notifications are not enabled:", message);
                return () => {};
            },
        };
    },
});
