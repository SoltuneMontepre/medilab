import { evaluateExpr } from "@web/core/py_js/py";
import { visitXML } from "@web/core/utils/xml";

export const BETTER = ["up", "down"];
// The measure that counts the records.
export const COUNT = "__count";

export class TrendArchParser {
  parse(arch, fields) {
    const archInfo = { title: "", dateField: null, months: 6, measures: [] };
    visitXML(arch, (node) => {
      if (node.tagName === "trend") {
        archInfo.title = node.getAttribute("string") || "";
        archInfo.dateField = node.getAttribute("date");
        const months = Number.parseInt(node.getAttribute("months"), 10);
        if (months > 0) {
          archInfo.months = months;
        }
      } else if (node.tagName === "count") {
        archInfo.measures.push({ name: COUNT, string: node.getAttribute("string"), better: null, options: {} });
      } else if (node.tagName === "field" && node.getAttribute("type") === "measure") {
        const name = node.getAttribute("name");
        const better = node.getAttribute("better");
        const options = node.getAttribute("options");
        archInfo.measures.push({
          name,
          string: node.getAttribute("string") || fields[name].string,
          better: BETTER.includes(better) ? better : null,
          widget: node.getAttribute("widget"),
          options: options ? evaluateExpr(options) : {},
        });
      }
    });
    return archInfo;
  }
}
