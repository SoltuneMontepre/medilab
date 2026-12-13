import { Component, onMounted, onWillDestroy, proxy, signal, t, useProps } from "@odoo/owl";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { registry } from "@web/core/registry";

// Keep the native form field as the submitted value and the no-JavaScript fallback.
export class PortalSelect extends Component {
    static template = "sol_commerce.PortalSelect";
    static components = { SelectMenu };
    props = useProps({ selectId: t.string() });
    root = signal.ref();
    state = proxy({ value: "" });

    setup() {
        this.select = document.getElementById(this.props.selectId);
        this.labels = [...this.select.labels];
        this.state.value = this.select.value;
        this.searchPlaceholder = this.select.parentElement.querySelector("[data-select-search]").textContent.trim();
        this.choices = this.getChoices();
        onMounted(() => {
            const trigger = this.root().querySelector(".o_select_menu_toggler");
            trigger.id = `${this.props.selectId}_trigger`;
            trigger.setAttribute("aria-label", this.select.getAttribute("aria-label"));
            trigger.setAttribute("aria-describedby", `${this.props.selectId}_value`);
            for (const label of this.labels) {
                label.htmlFor = trigger.id;
            }
            this.select.hidden = true;
        });
        onWillDestroy(() => {
            this.select.hidden = false;
            for (const label of this.labels) {
                label.htmlFor = this.props.selectId;
            }
        });
    }

    getChoices() {
        const options = [...this.select.options];
        const children = Map.groupBy(options, option => option.dataset.parent || "");
        const choices = [];
        const visited = new Set();
        const append = (option, parents = []) => {
            if (visited.has(option.value)) {
                return;
            }
            visited.add(option.value);
            const path = [...parents, option.textContent.trim()];
            choices.push({
                value: option.value,
                label: path.join(" / "),
                attrs: {
                    title: path.join(" / "),
                    "data-label": option.textContent.trim(),
                    "data-depth": parents.length,
                    "data-value": option.value,
                },
            });
            if (option.value) {
                for (const child of children.get(option.value) || []) {
                    append(child, path);
                }
            }
        };
        for (const option of children.get("") || []) {
            append(option);
        }
        for (const option of options) {
            append(option);
        }
        return choices;
    }

    get selectedLabel() {
        return this.choices.find(choice => choice.value === this.state.value)?.attrs["data-label"] || "";
    }

    onSelect(value) {
        this.state.value = value ?? "";
        this.select.value = this.state.value;
        this.select.dispatchEvent(new Event("change", { bubbles: true }));
    }
}

registry.category("public_components").add("sol_commerce.PortalSelect", PortalSelect);
