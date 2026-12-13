import { proxy } from "@odoo/owl";
import { useBus } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ControlPanel } from "@web/search/control_panel/control_panel";

patch(ControlPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.mlGroupState = proxy({ rev: 0 });
        if (this.env.searchModel) {
            useBus(this.env.searchModel, "update", () => {
                this.mlGroupState.rev += 1;
            });
        }
    },

    get showTaskQuickGroup() {
        void this.mlGroupState?.rev;
        const sm = this.env.searchModel;
        const viewType = this.env.config?.viewType;
        return Boolean(
            sm &&
                sm.resModel === "medilab.task" &&
                sm.globalContext?.view_switcher_left &&
                !this.uiService.isSmall &&
                viewType !== "form" &&
                viewType !== "calendar"
        );
    },

    isTaskGroupItemActive(item) {
        void this.mlGroupState?.rev;
        if (!item) {
            return false;
        }
        return Boolean(item.isActive || item.options?.some((opt) => opt.isActive));
    },

    get taskGroupItems() {
        void this.mlGroupState?.rev;
        const sm = this.env.searchModel;
        if (!sm) {
            return [];
        }
        const hideAssignee = Boolean(sm.globalContext?.hide_assignee);
        return sm
            .getSearchItems((item) => item.type === "groupBy" || item.type === "dateGroupBy")
            .filter((item) => !item.custom && !(hideAssignee && item.fieldName === "assignee_id"));
    },

    get activeTaskGroupLabel() {
        void this.mlGroupState?.rev;
        const active = this.taskGroupItems.find((item) => this.isTaskGroupItemActive(item));
        if (active) {
            return active.description;
        }
        const facet = this.env.searchModel?.facets?.find((f) => f.type === "groupBy");
        return facet?.values?.[0] || "";
    },

    get hasActiveTaskGrouping() {
        void this.mlGroupState?.rev;
        return Boolean(this.env.searchModel?.facets?.some((f) => f.type === "groupBy"));
    },

    clearTaskGrouping() {
        const sm = this.env.searchModel;
        if (!sm) {
            return;
        }
        for (const facet of [...sm.facets]) {
            if (facet.type === "groupBy") {
                sm.deactivateGroup(facet.groupId);
            }
        }
    },

    selectTaskGroup(item) {
        const sm = this.env.searchModel;
        if (!sm) {
            return;
        }
        const wasActive = this.isTaskGroupItemActive(item);
        this.clearTaskGrouping();
        if (wasActive) {
            return;
        }
        if (item.type === "dateGroupBy") {
            sm.toggleDateGroupBy(item.id, item.defaultIntervalId || "day");
        } else {
            sm.toggleSearchItem(item.id);
        }
    },
});
