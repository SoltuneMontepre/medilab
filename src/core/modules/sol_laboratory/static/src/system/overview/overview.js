import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class Overview extends Component {
  static template = "sol_laboratory.Overview";
  // The model a screen built on this one reads instead.
  static model = "medilab.overview";
  props = useProps(standardActionServiceProps);

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.state = proxy({ data: null, busy: false });
    onWillStart(() => this.load());
  }

  async load() {
    this.state.data = await this.orm.call(this.constructor.model, "get_overview_data", []);
  }

  async refresh() {
    if (this.state.busy) {
      return;
    }
    this.state.busy = true;
    try {
      await this.load();
    } finally {
      this.state.busy = false;
    }
  }

  barCount(section) {
    return section.statuses.reduce((count, status) => count + status.count, 0);
  }

  async open(sectionKey, countKey) {
    const action = await this.orm.call(this.constructor.model, "get_tile_action", [sectionKey, countKey]);
    await this.action.doAction(action);
  }
}

registry.category("actions").add("sol_laboratory.overview", Overview);
