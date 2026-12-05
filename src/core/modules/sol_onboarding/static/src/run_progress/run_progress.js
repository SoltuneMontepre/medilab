import { Component, onMounted, onWillUnmount, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const REFRESH_MILLISECONDS = 3000;

// The pages a run fetched and the records it staged per kind. While the run is running, the record is reloaded every few
// seconds so the counts rise without the administrator reloading the page; a record with unsaved changes is left alone.
export class RunProgressField extends Component {
  static template = "sol_onboarding.RunProgressField";
  props = useProps({ ...standardFieldProps });

  setup() {
    onMounted(() => {
      this.refresh = setInterval(() => this.reload(), REFRESH_MILLISECONDS);
    });
    onWillUnmount(() => clearInterval(this.refresh));
  }

  async reload() {
    const record = this.props.record;
    if (record.data.state === "running" && !record.dirty) {
      await record.load();
    }
  }

  get counts() {
    const progress = this.props.record.data[this.props.name] || { pages: 0, kinds: [] };
    return [[_t("Pages Fetched"), progress.pages], ...progress.kinds].map(([label, count]) => ({ label, count }));
  }
}

registry.category("fields").add("onboarding_run_progress", {
  component: RunProgressField,
  supportedTypes: ["json"],
});
