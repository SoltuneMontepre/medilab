import { Component, t, useProps } from "@odoo/owl";
import { useChart } from "@web/core/utils/chart_hook";

// A Chart.js chart drawn again whenever its configuration changes.
export class DashboardChart extends Component {
  static template = "sol_laboratory.DashboardChart";
  props = useProps({ config: t.object(), className: t.string().optional(""), label: t.string().optional("") });

  setup() {
    this.chart = useChart(() => this.props.config);
  }
}

// The theme's colours by meaning, read from Bootstrap's variables so the charts follow the theme.
export function chartColors() {
  const style = getComputedStyle(document.documentElement);
  const read = (name, fallback) => style.getPropertyValue(name).trim() || fallback;
  return {
    primary: read("--bs-primary", "#0a4d8c"),
    info: read("--bs-info", "#0083ef"),
    success: read("--bs-success", "#0b6e4f"),
    warning: read("--bs-warning", "#d97706"),
    danger: read("--bs-danger", "#c0392b"),
    muted: read("--bs-secondary-color", "#5b6880"),
    grid: read("--bs-border-color", "#dce3ec"),
  };
}

// A colour with transparency, for fills under lines.
export function fade(color, alpha) {
  const hex = color.replace("#", "");
  if (!/^[0-9a-f]{6}$/i.test(hex)) {
    return color;
  }
  const [r, g, b] = [0, 2, 4].map((index) => parseInt(hex.slice(index, index + 2), 16));
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

// Points are clickable: the pointer shows it.
export function pointerOnHover(event, elements) {
  event.native.target.style.cursor = elements.length ? "pointer" : "default";
}
