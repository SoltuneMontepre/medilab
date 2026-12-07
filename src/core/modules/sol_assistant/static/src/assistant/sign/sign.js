import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { assistantApi } from "../api";

// The screen where the person keeps their signature and signing authenticator.
const MY_SIGNATURE = "sol_laboratory.action_medilab_my_signature";

// A document the person signs themselves: the assistant never signs. Sign opens the document's own signing dialog, as
// its Sign button does, always with its Sign button, and once it closes the server says whether the signature stands,
// which the block shows. When something refuses the signature anyway,
// the block says what in plain words, lists what the person must set up first and opens My Signature, and no dialog
// opens.
export class AssistantSign extends Component {
  static template = "sol_assistant.AssistantSign";
  props = useProps({ sign: t.object() });

  setup() {
    this.orm = useService("orm");
    this.actionService = useService("action");
    // Whether the document waits for the person's signature now, and whether they signed it from this block.
    this.local = proxy({ waiting: false, signed: false, busy: false });
    onWillStart(async () => {
      if (!this.sign.blocked) {
        this.local.waiting = await this.canSign();
      }
    });
  }

  get sign() {
    return this.props.sign;
  }

  get outcome() {
    if (this.local.signed) {
      return { label: _t("Signed"), tone: "success" };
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
      const action = await assistantApi.signedAction(this.sign.actionId);
      this.local.signed = action?.state === "done";
      this.local.waiting = !this.local.signed && (await this.canSign());
    } finally {
      this.local.busy = false;
    }
  }

  openMySignature() {
    return this.actionService.doAction(MY_SIGNATURE);
  }
}
