import { Component, signal, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { useModel } from "@web/model/model";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

const GROUP_BY_TYPES = new Set(["groupBy", "dateGroupBy"]);

export class TrendController extends Component {
  static template = "sol_laboratory.TrendView";
  static components = { Layout, SearchBar, CogMenu };
  props = useProps({
    ...standardViewProps,
    Model: t.function(),
    modelParams: t.object(),
    Renderer: t.function(),
  });
  rootRef = signal.ref();

  setup() {
    this.action = useService("action");
    this.model = useModel(this.props.Model, this.props.modelParams);
    useSetupAction({ rootRef: this.rootRef });
    this.searchBarToggler = useSearchBarToggler();
  }

  // Opens Odoo's graph of one measure as lines by period, split by the same group-bys and keeping the filters.
  async openMeasure(measure) {
    const { searchModel, config } = this.env;
    const { dateField } = this.model.meta;
    const { range, interval, seriesGroupBy } = this.model.data;
    const domain = searchModel.globalDomain || [];
    const searchState = JSON.parse(JSON.stringify(searchModel.exportState()));
    searchState.query = searchState.query.filter(({ searchItemId }) => !GROUP_BY_TYPES.has(searchModel.searchItems[searchItemId]?.type));
    // A favorite comes back as a plain filter of its conditions, as the graph would otherwise restore its groupings.
    for (const { searchItemId } of searchState.query) {
      const item = searchState.searchItems[searchItemId];
      if (item?.type === "favorite") {
        searchState.searchItems[searchItemId] = {
          id: item.id,
          groupId: item.groupId,
          type: "filter",
          description: item.description,
          domain: item.domain,
          context: Object.fromEntries(Object.entries(item.context || {}).filter(([key]) => key !== "group_by")),
        };
      }
    }
    const views = config.views.filter(([, type]) => type !== "trend");
    views.sort(([, a], [, b]) => (b === "graph") - (a === "graph"));
    await this.action.doAction(
      {
        type: "ir.actions.act_window",
        name: measure.string,
        res_model: this.props.resModel,
        views,
        search_view_id: [searchModel.searchViewId, ""],
        domain: range ? [...domain, ...this.model.rangeDomain(range).toList()] : domain,
        context: {
          ...this.props.context,
          graph_measure: measure.name,
          graph_mode: "line",
          graph_stacked: false,
          graph_groupbys: [`${dateField}:${interval}`, ...seriesGroupBy],
        },
      },
      { props: { globalState: { searchModel: JSON.stringify(searchState) } } },
    );
  }
}
