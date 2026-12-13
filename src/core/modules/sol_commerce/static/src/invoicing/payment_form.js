import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

class PaymentFormController extends FormController {
    async beforeExecuteActionButton(clickParams) {
        const payment = this.model.root;
        // A reported transfer may have no verified receipt time when Accounting rejects it.
        if (clickParams.name === "action_open_payment_rejection" && !payment.isNew && !(await payment.isDirty())) {
            return true;
        }
        return super.beforeExecuteActionButton(clickParams);
    }
}

registry.category("views").add("medilab_payment_form", {
    ...formView,
    Controller: PaymentFormController,
});
