import { Component, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

// A link that opens the expected samples tab and scrolls to the first line of the kind the message counts.
export class JumpToLines extends Component {
    static template = "sol_commerce.JumpToLines";
    props = useProps({ ...standardWidgetProps, target: t.string() });

    onClick(ev) {
        ev.preventDefault();
        const tab = document.querySelector(".o_form_view .o_notebook .nav-link[name='order_lines']");
        tab?.click();
        setTimeout(() => {
            const rows = document.querySelectorAll(`.o_form_view .o_medilab_line_${this.props.target}`);
            rows[0]?.scrollIntoView({ behavior: "smooth", block: "center" });
            for (const row of rows) {
                row.classList.remove("o_medilab_line_pulse");
                void row.offsetWidth;
                row.classList.add("o_medilab_line_pulse");
            }
        }, 100);
    }
}

registry.category("view_widgets").add("medilab_jump_to_lines", {
    component: JumpToLines,
    extractProps: ({ attrs }) => ({ target: attrs.target }),
});
