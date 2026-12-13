import { ListRenderer } from "@web/views/list/list_renderer";
import { patch } from "@web/core/utils/patch";

function loadedRecords(list) {
    if (list.groups) {
        return list.groups.flatMap((group) => (group.list ? loadedRecords(group.list) : []));
    }
    return list.records || [];
}

// A column with the hide_when_empty option shows only when a loaded row has a value in it, so a list shared by
// several kinds of work does not show the columns of a kind it does not hold.
patch(ListRenderer.prototype, {
    getActiveColumns() {
        const columns = super.getActiveColumns();
        if (!columns.some((column) => column.options?.hide_when_empty)) {
            return columns;
        }
        const records = loadedRecords(this.props.list);
        return columns.filter(
            (column) => !column.options?.hide_when_empty || records.some((record) => record.data[column.name]),
        );
    },
});
