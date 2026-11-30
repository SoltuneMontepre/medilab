import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const OVERVIEW_MODEL = "medilab.overview";
// The most tiles a section holds to take a third or two thirds of the width.
const SMALL_SECTION = 3;
const MEDIUM_SECTION = 6;

export class Overview extends Component {
  static template = "sol_laboratory.Overview";
  props = useProps(standardActionServiceProps);

  setup() {
    this.orm = useService("orm");
    this.action = useService("action");
    this.state = proxy({ sections: null, busy: false });
    onWillStart(() => this.load());
  }

  async load() {
    this.state.sections = await this.orm.call(OVERVIEW_MODEL, "get_overview_data", []);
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

  sizeClass(section) {
    const tiles = section.rows.reduce((count, row) => count + row.length, 0);
    if (tiles <= SMALL_SECTION) {
      return "o_overview_small";
    }
    return tiles <= MEDIUM_SECTION ? "o_overview_medium" : "o_overview_large";
  }

  async openTile(section, tile) {
    const action = await this.orm.call(OVERVIEW_MODEL, "get_tile_action", [section.key, tile.key]);
    await this.action.doAction(action);
  }
}

registry.category("actions").add("sol_laboratory.overview", Overview);
