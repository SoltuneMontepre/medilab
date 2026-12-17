import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { assistantApi } from "../api";

// The screen where the person keeps their signature and signing authenticator.
const MY_SIGNATURE = "sol_laboratory.action_medilab_my_signature";

// A document the person signs themselves: the assistant never signs. Sign opens the document's own signing dialog, as
// its Sign button does, always with its Sign button, and once it closes the server says whether the signature stands,
// which the block shows with the conversation's chips as they are now. A signing that closed unsigned is asked about
// again when the block is drawn, as the person may have signed since, and offers Sign again while the document waits
// for their signature. When something refuses the signature anyway,
// the block says what in plain words, lists what the person must set up first and opens My Signature, and no dialog
// opens.
export class AssistantSign extends Component {
  static template = "sol_assistant.AssistantSign";
  props = useProps({ sign: t.object() });

  setup() {
    this.orm = useService("orm");
    this.actionService = useService("action");
    this.assistant = useService("sol_assistant");
    // Whether the document waits for the person's signature now, and whether the signing was done or closed unsigned,
    // as the action's state says.
    this.local = proxy({ waiting: false, state: this.sign.state || "signing", busy: false });
    onWillStart(async () => {
      if (this.sign.blocked) {
        return;
      }
      if (this.local.state === "cancelled") {
        await this.settle();
      } else if (this.local.state === "signing") {
        this.local.waiting = await this.canSign();
      }
    });
  }

  get sign() {
    return this.props.sign;
  }

  get outcome() {
    if (this.local.state === "done") {
      return { label: _t("Signed"), tone: "success" };
    }
    if (this.local.state === "cancelled") {
      return { label: _t("Not signed"), tone: "muted" };
    }
    return this.local.waiting ? null : { label: _t("Not waiting for your signature"), tone: "muted" };
  }

  async canSign() {
    const [read] = await this.orm.read(this.sign.model, [this.sign.id], ["approval_can_sign"]);
    return Boolean(read?.approval_can_sign);
  }

  async open() {
    this.local.busy = true;
    try {
      const dialog = await this.orm.call(this.sign.model, "action_request_sign", [[this.sign.id]], {
        context: { assistant_signing: true },
      });
      if (dialog?.type) {
        await new Promise((resolve) => this.actionService.doAction(dialog, { onClose: resolve }));
      }
      await this.settle();
    } finally {
      this.local.busy = false;
    }
  }

  // The signing as the server reads it now, kept on the block's part so it is drawn so again; once signed, the screen
  // and the conversation's chips show the document as it is now.
  async settle() {
    const action = await assistantApi.signedAction(this.sign.actionId);
    if (action?.state) {
      this.local.state = action.state;
      this.sign.state = action.state;
    }
    if (this.local.state === "done") {
      this.assistant.showChanges([action]);
      this.assistant.refreshChips([...(action.records || []), { model: this.sign.model, id: this.sign.id }]);
    }
    this.local.waiting = this.local.state !== "done" && (await this.canSign());
  }

  openMySignature() {
    return this.actionService.doAction(MY_SIGNATURE);
  }
}
