import { onMounted, onPatched, onWillPatch, onWillUnmount, proxy, useOnChange } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useSubEnv } from "@web/owl2/utils";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { needsRecordCards, observeTableWidth } from "./record_cards";

function createRecordLayout() {
    return proxy({ available: false, preferTable: false });
}

patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        this.recordLayout = createRecordLayout();
        useSubEnv({ medilabRecordLayout: this.props.display.controlPanel ? this.recordLayout : null });
    },
});

patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.recordLayout = this.env.medilabRecordLayout || createRecordLayout();
        if (!this.canShowRecordCards) {
            return;
        }
        let disconnect;
        onMounted(() => {
            if (this.tableRef()) {
                disconnect = observeTableWidth(this.rootRef(), () => this.updateRecordCards());
                this.updateRecordCards();
            }
        });
        useOnChange(() => [this.recordLayout.preferTable], (preferTable) => {
            if (this.tableRef()) {
                this.updateRecordCards();
                if (preferTable) {
                    this.columnWidths.resetWidths();
                }
            }
        });
        // Odoo measures native header widths when columns or records change.
        onWillPatch(() => this.tableRef()?.classList.remove("o_ml_record_cards"));
        onPatched(() => this.updateRecordCards());
        onWillUnmount(() => {
            disconnect?.();
            this.recordLayout.available = false;
        });
    },

    get canShowRecordCards() {
        const arch = this.props.archInfo;
        return !this.isX2Many && !arch.editable && !arch.className?.split(/\s+/).includes("o_medilab_comparison");
    },

    get hasSelectors() {
        return super.hasSelectors || (!this.isX2Many && this.props.allowSelectors);
    },

    updateRecordCards() {
        const table = this.tableRef();
        const root = this.rootRef();
        if (!table || !root) {
            return;
        }
        table.classList.remove("o_ml_record_cards");
        const headers = Array.from(table.tHead?.rows[0]?.cells ?? []);
        // A list leads with its record's identifier, whatever its field is called.
        const identifier = headers.find(cell => cell.dataset.name);
        const keys = headers.filter(cell =>
            cell === identifier ||
            /(^|_)(name|code|reference|ref|status|state|stage_id)$/.test(cell.dataset.name) ||
            cell.classList.contains("o_list_button")
        );
        const compact = root.clientWidth > 0 && !this.props.list.editedRecord && needsRecordCards(table, root, keys);
        table.classList.toggle("o_ml_record_cards", compact && !this.recordLayout.preferTable);
        this.recordLayout.available = compact;
    },
});
