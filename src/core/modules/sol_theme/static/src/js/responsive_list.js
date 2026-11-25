import { onMounted, onPatched, onWillPatch, onWillUnmount } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";
import { needsRecordCards, observeTableWidth } from "./record_cards";

patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        let disconnect;
        onMounted(() => {
            if (this.tableRef() && this.canShowRecordCards) {
                disconnect = observeTableWidth(this.rootRef(), () => this.updateRecordCards());
                this.updateRecordCards();
            }
        });
        // Odoo measures native header widths when columns or records change.
        onWillPatch(() => this.tableRef()?.classList.remove("o_ml_record_cards"));
        onPatched(() => {
            if (disconnect) {
                this.updateRecordCards();
            }
        });
        onWillUnmount(() => disconnect?.());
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
        const keys = headers.filter(cell =>
            /(^|_)(name|code|reference|ref|status|state|stage_id)$/.test(cell.dataset.name) ||
            cell.classList.contains("o_list_button")
        );
        const compact = root.clientWidth > 0 && !this.props.list.editedRecord && needsRecordCards(table, root, keys);
        root.classList.toggle("o_ml_layout_choice", compact);
        table.classList.toggle("o_ml_record_cards", compact && !this.preferRecordTable);
    },

    toggleRecordTable() {
        this.preferRecordTable = !this.preferRecordTable;
        this.updateRecordCards();
        if (this.preferRecordTable) {
            this.columnWidths.resetWidths();
        }
    },
});
