import { Component, onMounted, onWillUnmount, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const WIZARD_MODEL = "medilab.department.handover";
const POLL_MILLISECONDS = 5000;

// While the handover dialog waits for the departments to scan the labels, it reads the statuses of its handovers every
// few seconds, only while the page is in view, shows each receipt and ends once no handover is delivering any more.
export class DepartmentHandoverReceipts extends Component {
  static template = "sol_laboratory.DepartmentHandoverReceipts";
  props = useProps({ ...standardWidgetProps });

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.polling = false;
    this.onVisibilityChange = () => this.poll();
    onMounted(() => {
      this.timer = setInterval(() => this.poll(), POLL_MILLISECONDS);
      document.addEventListener("visibilitychange", this.onVisibilityChange);
    });
    onWillUnmount(() => this.stop());
  }

  stop() {
    clearInterval(this.timer);
    this.timer = null;
    document.removeEventListener("visibilitychange", this.onVisibilityChange);
  }

  async poll() {
    if (!this.timer || this.polling || document.visibilityState !== "visible") {
      return;
    }
    this.polling = true;
    try {
      const progress = await this.orm.silent.call(WIZARD_MODEL, "receipt_progress", [[this.props.record.resId]]);
      if (!this.timer) {
        return;
      }
      if (progress.next) {
        this.stop();
        await this.action.doAction(progress.next);
      } else if (this.changed(progress.statuses)) {
        await this.props.record.load();
      }
    } catch {
      // A failed read is tried again at the next tick.
    } finally {
      this.polling = false;
    }
  }

  changed(statuses) {
    const shown = this.props.record.data.handover_ids.records;
    const current = new Map(statuses);
    return shown.length !== current.size || shown.some((handover) => current.get(handover.resId) !== handover.data.status);
  }
}

registry.category("view_widgets").add("department_handover_receipts", {
  component: DepartmentHandoverReceipts,
});
