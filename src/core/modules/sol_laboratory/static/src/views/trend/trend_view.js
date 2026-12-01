import { registry } from "@web/core/registry";
import { TrendArchParser } from "./trend_arch_parser";
import { TrendController } from "./trend_controller";
import { TrendModel } from "./trend_model";
import { TrendRenderer } from "./trend_renderer";

// One small line chart per measure of a report, by period of its date field.
export const trendView = {
  type: "trend",
  Controller: TrendController,
  Renderer: TrendRenderer,
  Model: TrendModel,
  ArchParser: TrendArchParser,
  searchMenuTypes: ["filter", "groupBy", "favorite"],

  props: (genericProps, view) => {
    const { arch, fields, resModel } = genericProps;
    const archInfo = new view.ArchParser().parse(arch, fields);
    return {
      ...genericProps,
      modelParams: { ...archInfo, fields, resModel },
      Model: view.Model,
      Renderer: view.Renderer,
    };
  },
};

registry.category("views").add("trend", trendView);
