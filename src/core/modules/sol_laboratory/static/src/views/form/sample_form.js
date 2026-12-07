import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

class SampleFormController extends FormController {
    async beforeExecuteActionButton(clickParams) {
        const sample = this.model.root;
        // Folder review uses the saved sample before staff enter its receipt fields.
        if (clickParams.name === "action_create_laboratory_folders" && !sample.isNew && !(await sample.isDirty())) {
            return true;
        }
        return super.beforeExecuteActionButton(clickParams);
    }
}

registry.category("views").add("medilab_sample_form", {
    ...formView,
    Controller: SampleFormController,
});
