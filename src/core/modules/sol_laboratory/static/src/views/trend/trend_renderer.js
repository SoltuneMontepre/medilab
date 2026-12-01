import { Component, t, useProps } from "@odoo/owl";
import { cookie } from "@web/core/browser/cookie";
import { getColor } from "@web/core/colors/colors";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useChart } from "@web/core/utils/chart_hook";
import { formatFloat, formatInteger, formatMonetary } from "@web/views/fields/formatters";

const formatters = registry.category("formatters");

// How a period reads on the axis and in full.
const SHORT_LABELS = {
  day: (date) => date.toLocaleString({ day: "numeric", month: "short" }),
  week: (date) => _t("W%(week)s", { week: date.localWeekNumber }),
  month: (date) => date.toLocaleString({ month: "short", year: "2-digit" }),
  quarter: (date) => _t("Q%(quarter)s %(year)s", { quarter: date.quarter, year: date.year }),
  year: (date) => String(date.year),
};
const LONG_LABELS = {
  ...SHORT_LABELS,
  day: (date) => date.toLocaleString({ day: "numeric", month: "long", year: "numeric" }),
  week: (date) => _t("Week %(week)s, %(year)s", { week: date.localWeekNumber, year: date.localWeekYear }),
  month: (date) => date.toLocaleString({ month: "long", year: "numeric" }),
};

// The sign and icon of a change, by the sign of its difference.
const TRENDS = {
  1: { sign: "+", icon: "trending_up" },
  [-1]: { sign: "−", icon: "trending_down" },
  0: { sign: "", icon: "trending_flat" },
};

// Formats a measure's values as its field, or its widget, does.
function makeFormatter(measure, field) {
  if (measure.widget && formatters.contains(measure.widget)) {
    const formatter = formatters.get(measure.widget);
    const options = formatter.extractOptions ? formatter.extractOptions({ options: measure.options, attrs: {} }) : {};
    return (value) => formatter(value, options);
  }
  return (value, { compact = false } = {}) => {
    const humanReadable = compact && Math.abs(value) >= 1000;
    if (field.type === "monetary") {
      return formatMonetary(value, { currencyId: user.activeCompany.currency_id, humanReadable });
    }
    if (field.type === "integer" && field.aggregator !== "avg" && !humanReadable) {
      return formatInteger(value);
    }
    return formatFloat(value, { digits: [16, 1], humanReadable, decimals: 1 });
  };
}

export class TrendCard extends Component {
  static template = "sol_laboratory.TrendCard";
  props = useProps({
    card: t.object(),
    field: t.object(),
    periods: t.array(),
    interval: t.string(),
    onOpen: t.function(),
  });

  setup() {
    this.chart = useChart(() => this.chartConfig);
  }

  get format() {
    return makeFormatter(this.props.card.measure, this.props.field);
  }

  get latest() {
    const { values } = this.props.card;
    return values.length ? values[values.length - 1] : null;
  }

  get latestLabel() {
    const { periods, interval } = this.props;
    return periods.length ? LONG_LABELS[interval](periods[periods.length - 1]) : "";
  }

  // The change from the period before, coloured by whether the measure is better higher or lower.
  get change() {
    const { values, measure } = this.props.card;
    const { periods, interval } = this.props;
    const previous = values.length > 1 ? values[values.length - 2] : null;
    if (this.latest === null || previous === null) {
      return null;
    }
    const delta = this.latest - previous;
    const direction = Math.sign(Math.round(delta * 1000));
    let tone = "muted";
    if (direction && measure.better) {
      tone = direction > 0 === (measure.better === "up") ? "success" : "danger";
    }
    const amount = this.format(Math.abs(delta));
    const { sign, icon } = TRENDS[direction];
    return {
      text: _t("%(change)s vs %(period)s", { change: `${sign}${amount}`, period: LONG_LABELS[interval](periods.at(-2)) }),
      icon,
      tone,
    };
  }

  get chartConfig() {
    const { card, periods, interval } = this.props;
    const colorScheme = cookie.get("color_scheme");
    const lines = card.series.length ? card.series : [{ label: card.measure.string, values: card.values }];
    const datasets = lines.map((line, index) => {
      const color = getColor(index, colorScheme, lines.length);
      return {
        label: line.label,
        data: line.values,
        borderColor: color,
        backgroundColor: color,
        borderWidth: 2,
        pointRadius: periods.length > 12 ? 0 : 3,
        pointHoverRadius: 5,
        cubicInterpolationMode: "monotone",
        spanGaps: false,
      };
    });
    return {
      type: "line",
      data: { labels: periods.map((period) => SHORT_LABELS[interval](period)), datasets },
      options: {
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            display: card.series.length > 0,
            position: "bottom",
            labels: { boxWidth: 10, boxHeight: 10, font: { size: 11 } },
          },
          tooltip: {
            callbacks: {
              title: (items) => LONG_LABELS[interval](periods[items[0].dataIndex]),
              label: (item) => `${item.dataset.label}: ${item.raw === null ? "–" : this.format(item.raw)}`,
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 8, font: { size: 11 } } },
          y: {
            beginAtZero: true,
            ticks: {
              maxTicksLimit: 4,
              font: { size: 11 },
              callback: (value) => this.format(value, { compact: true }),
            },
          },
        },
      },
    };
  }

  onKeydown(ev) {
    if (["Enter", " "].includes(ev.key)) {
      ev.preventDefault();
      this.props.onOpen(this.props.card.measure);
    }
  }
}

export class TrendRenderer extends Component {
  static template = "sol_laboratory.TrendRenderer";
  static components = { TrendCard };
  props = useProps({
    model: t.object(),
    data: t.object(),
    openMeasure: t.function(),
  });

  get model() {
    return this.props.model;
  }
}
