import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { RecordChip } from "../record_chip/record_chip";

// How long the main screen is watched for the place to show, and how long the place stays lit.
const FIND_FOR = 3000;
const LIT_FOR = 2500;

// Where on MediLab's screens the person does what the assistant cannot do for them: what they want, the record as its
// chip, what applies to it in its state, the steps there, why they cannot do it now when they cannot, and a button
// named by the record's type, such as "Open the payment", which opens the screen beside the panel and brings the tab,
// field or button into view. A record given without its type shows no chip, and a place on another screen than the
// record's opens that screen with Show me, so a raw name is never shown alone.
export class AssistantGuide extends Component {
  static template = "sol_assistant.AssistantGuide";
  static components = { RecordChip };
  props = useProps({ guide: t.object() });

  setup() {
    this.actionService = useService("action");
  }

  get guide() {
    return this.props.guide;
  }

  get showLabel() {
    const type = this.guide.opens_record && this.guide.record?.type;
    return type ? _t("Open the %s", type.toLowerCase()) : _t("Show me");
  }

  // Why the person cannot do it now, in their words; a place the screen does not have says nothing more.
  get blocked() {
    const reasons = {
      no_screen: _t("None of your menus opens this screen."),
      hidden: _t("Your screen does not show this."),
      not_now: _t("This is not shown in the record's current status."),
      read_only: _t("You cannot change this now."),
    };
    return this.guide.reachable ? "" : reasons[this.guide.reason] || "";
  }

  async show() {
    const guide = this.guide;
    const options = {};
    if (guide.record && guide.opens_record) {
      Object.assign(options, { viewType: "form", props: { resId: guide.record.id } });
    } else if (guide.url.endsWith("/new")) {
      options.viewType = "form";
    }
    await this.actionService.doAction(guide.action, options);
    const tab = guide.tab && (await this.find(`.o_notebook_headers .nav-link[name="${CSS.escape(guide.tab)}"]`));
    if (tab && !tab.classList.contains("active")) {
      tab.click();
    }
    const place =
      (guide.field && `.o_form_view [name="${CSS.escape(guide.field)}"]`) ||
      (guide.button && `.o_form_view button[name="${CSS.escape(guide.button)}"]`) ||
      (guide.tab && `.o_notebook_headers .nav-link[name="${CSS.escape(guide.tab)}"]`);
    const found = place && (await this.find(place));
    if (found) {
      found.scrollIntoView({ block: "center", behavior: "smooth" });
      found.classList.add("o_assistant_spotlight");
      setTimeout(() => found.classList.remove("o_assistant_spotlight"), LIT_FOR);
    }
  }

  // The element of the main screen the selector names, once it shows, or nothing.
  find(selector) {
    const until = Date.now() + FIND_FOR;
    return new Promise((resolve) => {
      const look = () => {
        const found = document.querySelector(`.o_action_manager ${selector}`);
        if (found || Date.now() > until) {
          resolve(found);
        } else {
          requestAnimationFrame(look);
        }
      };
      look();
    });
  }
}
