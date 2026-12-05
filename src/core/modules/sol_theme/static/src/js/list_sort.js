import { Component, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";

function orderMatches(first, second) {
    if (!first || !second || first.length !== second.length) {
        return false;
    }
    return first.every(
        (entry, index) =>
            entry.name === second[index].name && Boolean(entry.asc) === Boolean(second[index].asc)
    );
}

function hasHandleColumn(columns) {
    return (columns || []).some((column) => column.isHandle);
}

export function getRecentDefaultOrder(fields, columns, fallbackOrder) {
    if (hasHandleColumn(columns)) {
        return fallbackOrder;
    }
    if (fields?.write_date?.sortable) {
        return [
            { name: "write_date", asc: false },
            { name: "id", asc: false },
        ];
    }
    if (fields?.create_date?.sortable) {
        return [
            { name: "create_date", asc: false },
            { name: "id", asc: false },
        ];
    }
    return fallbackOrder;
}

function isDescendingFirst(fieldType) {
    return fieldType === "date" || fieldType === "datetime";
}

export class ListSortMenu extends Component {
    static template = "sol_theme.ListSortMenu";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        orderBy: t.array(),
        fields: t.object(),
        columns: t.array(),
        context: t.object(),
        originalDefaultOrder: t.array(),
        onApplyOrder: t.function(),
    });

    get defaultPreset() {
        const original = this.props.originalDefaultOrder || [];
        if (!original.length) {
            return null;
        }
        if (original[0].name === "write_date" || original[0].name === "create_date") {
            return null;
        }
        return {
            key: "__default__",
            isDefault: true,
            label: _t("Default order"),
            orderBy: original,
        };
    }

    get presets() {
        const items = [];
        if (this.props.fields?.write_date?.sortable) {
            items.push({
                key: "write_date",
                fieldName: "write_date",
                label: _t("Recently updated"),
                defaultAsc: false,
            });
        }
        if (this.props.fields?.create_date?.sortable) {
            items.push({
                key: "create_date",
                fieldName: "create_date",
                label: _t("Newest created"),
                defaultAsc: false,
            });
        }
        if (this.defaultPreset) {
            items.push(this.defaultPreset);
        }
        return items;
    }

    get columnOptions() {
        const presetNames = new Set(this.presets.map((item) => item.fieldName).filter(Boolean));
        const seen = new Set();
        const options = [];
        for (const column of this.props.columns || []) {
            if (column.type !== "field" || column.isHandle || !column.hasLabel || !column.label) {
                continue;
            }
            if (presetNames.has(column.name) || seen.has(column.name)) {
                continue;
            }
            if (column.column_invisible && evaluateBooleanExpr(column.column_invisible, this.props.context)) {
                continue;
            }
            const field = this.props.fields?.[column.name];
            if (!field?.sortable && !column.options?.allow_order) {
                continue;
            }
            seen.add(column.name);
            options.push({
                key: column.name,
                fieldName: column.name,
                label: column.label,
                defaultAsc: !isDescendingFirst(field?.type),
            });
        }
        return options;
    }

    get hasOptions() {
        return this.presets.length > 0 || this.columnOptions.length > 0;
    }

    get isDefaultActive() {
        return Boolean(this.defaultPreset && orderMatches(this.props.orderBy, this.defaultPreset.orderBy));
    }

    isItemActive(item) {
        if (item.isDefault) {
            return this.isDefaultActive;
        }
        if (this.isDefaultActive) {
            return false;
        }
        return this.props.orderBy.length > 0 && this.props.orderBy[0].name === item.fieldName;
    }

    getItemIcon(item) {
        if (!this.isItemActive(item)) {
            return null;
        }
        if (item.isDefault) {
            return "check";
        }
        return this.props.orderBy[0].asc ? "arrow_upward" : "arrow_downward";
    }

    get activeLabel() {
        for (const item of [...this.presets, ...this.columnOptions]) {
            if (this.isItemActive(item)) {
                return item.label;
            }
        }
        return _t("Sort");
    }

    get activeDirectionIcon() {
        if (this.isDefaultActive || !this.props.orderBy.length) {
            return null;
        }
        return this.props.orderBy[0].asc ? "arrow_upward" : "arrow_downward";
    }

    selectItem(item) {
        if (item.isDefault) {
            this.props.onApplyOrder(item.orderBy.map((entry) => ({ ...entry })));
            return;
        }
        const asc = this.isItemActive(item) ? !this.props.orderBy[0].asc : item.defaultAsc;
        const orderBy =
            item.fieldName === "id"
                ? [{ name: "id", asc }]
                : [
                      { name: item.fieldName, asc },
                      { name: "id", asc },
                  ];
        this.props.onApplyOrder(orderBy);
    }
}

function registerListSortComponent(controller) {
    if (controller?.components && !controller.components.ListSortMenu) {
        controller.components = {
            ...controller.components,
            ListSortMenu,
        };
    }
}

registerListSortComponent(ListController);

const viewRegistry = registry.category("views");
for (const [, view] of viewRegistry.getEntries()) {
    if (view?.Controller?.prototype instanceof ListController || view?.Controller === ListController) {
        registerListSortComponent(view.Controller);
    }
}
viewRegistry.addEventListener("UPDATE", ({ detail }) => {
    const controller = detail?.value?.Controller;
    if (
        detail?.operation === "add" &&
        (controller?.prototype instanceof ListController || controller === ListController)
    ) {
        registerListSortComponent(controller);
    }
});

patch(ListController.prototype, {
    get modelParams() {
        const params = super.modelParams;
        params.defaultOrderBy = getRecentDefaultOrder(
            this.props.fields,
            this.archInfo.columns,
            this.archInfo.defaultOrder
        );
        return params;
    },

    async applyListSort(orderBy) {
        if (this.editedRecord && !(await this.editedRecord.save())) {
            return;
        }
        await this.model.root.load({ orderBy, offset: 0 });
    },
});
