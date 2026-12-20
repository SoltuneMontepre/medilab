import { onMounted, onWillUnmount, proxy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { CalendarController } from "@web/views/calendar/calendar_controller";
import { calendarView } from "@web/views/calendar/calendar_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { TimelineController } from "../../views/timeline/timeline_controller";
import { timelineView } from "../../views/timeline/timeline_view";
import { TaskDrawer } from "./task_drawer";

const TASK_MODEL = "medilab.task";
const REASSIGN_ACTION = "sol_laboratory.action_medilab_task_reassign";

function collectLoadedIds(root) {
    if (!root) {
        return [];
    }
    if (root.groups?.length) {
        return root.groups.flatMap((group) => (group.list ? collectLoadedIds(group.list) : []));
    }
    return (root.records || []).map((rec) => rec.resId).filter(Boolean);
}

const FINAL_STATUSES = ["done", "cancelled"];

// Which header actions suit at least one selected task, so a button that would skip every one stays hidden.
function selectionContext(root) {
    const rows = (root?.selection || []).map((record) => record.data);
    return {
        selection_can_claim: rows.some((row) => row.in_my_queue),
        selection_can_start: rows.some((row) => row.can_start),
        selection_can_done: rows.some(
            (row) =>
                row.is_mine &&
                !row.closed_by_system &&
                !row.is_collection &&
                ["assigned", "in_progress"].includes(row.status),
        ),
        selection_can_cancel: rows.some((row) => !row.closed_by_system && !FINAL_STATUSES.includes(row.status)),
    };
}

function evalWithSelection(root, modifier) {
    const evalContext = root.evalContext;
    return evaluateBooleanExpr(modifier, {
        ...evalContext,
        context: { ...evalContext.context, ...selectionContext(root) },
    });
}

function attachTaskDrawer(controller, getIds, reloadView) {
    const orm = useService("orm");
    const action = useService("action");
    const dialog = useService("dialog");
    const notification = useService("notification");

    const drawer = proxy({
        taskId: null,
        token: 0,
    });

    const close = () => {
        drawer.taskId = null;
    };

    const open = (taskId) => {
        if (!taskId) {
            return;
        }
        drawer.taskId = drawer.taskId === taskId ? null : taskId;
    };

    const navState = () => {
        const ids = getIds();
        const idx = ids.indexOf(drawer.taskId);
        return {
            hasPrev: idx > 0,
            hasNext: idx >= 0 && idx < ids.length - 1,
            index: idx,
            ids,
        };
    };

    const navigate = (delta) => {
        const { index, ids } = navState();
        const nextId = ids[index + delta];
        if (nextId) {
            drawer.taskId = nextId;
        }
    };

    const onKeydown = (event) => {
        if (document.querySelector(".modal") || !drawer.taskId) {
            return;
        }
        if (event.key === "Escape") {
            close();
        } else if (event.altKey && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
            event.preventDefault();
            navigate(event.key === "ArrowDown" ? 1 : -1);
        }
    };

    onMounted(() => document.addEventListener("keydown", onKeydown));
    onWillUnmount(() => document.removeEventListener("keydown", onKeydown));

    const refresh = async () => {
        await reloadView();
        drawer.token += 1;
    };

    const openDocument = async (task) => {
        const res = await orm.call(TASK_MODEL, "action_open_document", [[task.id]]);
        if (res && typeof res === "object") {
            await action.doAction(res, { onClose: refresh });
        }
    };

    const openAnyRecord = async (model, resId) => {
        await action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: resId,
            views: [[false, "form"]],
        });
    };

    const openFullTask = (taskId) => {
        dialog.add(FormViewDialog, {
            resModel: TASK_MODEL,
            resId: taskId,
            title: _t("Task"),
            onRecordSaved: refresh,
        });
    };

    const runTaskAction = async (task, actionKey) => {
        const id = task.id;
        if (actionKey === "assign") {
            await action.doAction(REASSIGN_ACTION, {
                additionalContext: { active_ids: [id] },
                onClose: refresh,
            });
            return;
        }
        const methodMap = {
            claim: "action_claim",
            start: "action_open_start_collection",
            confirm_arrival: "action_open_arrival",
            done: "action_done",
            book_machine: "action_book_machine",
            trip_record: "action_open_trip_record",
            assign_sample: "action_assign_sample",
            fail_collection: "action_open_collection_failure",
            cancel: "action_cancel",
            open_lab_files: "action_open_laboratory_files",
        };
        const method = methodMap[actionKey];
        if (!method) {
            return;
        }
        // As a form's button does, so the server completes the action it answers, such as a dialog's views.
        const res = await rpc(`/web/dataset/call_button/${TASK_MODEL}/${method}`, {
            model: TASK_MODEL,
            method,
            args: [[id]],
            kwargs: { context: user.context },
        });
        if (res && typeof res === "object") {
            if (actionKey === "claim" && res.res_model === TASK_MODEL) {
                notification.add(_t("Task claimed."), { type: "success" });
                await refresh();
                return;
            }
            await action.doAction(res, { onClose: refresh });
        } else {
            await refresh();
        }
    };

    controller.drawer = drawer;
    controller.openDrawer = open;
    controller.closeDrawer = close;
    controller.navigateDrawer = navigate;
    controller.getDrawerNav = navState;
    controller.onDrawerOpenDocument = openDocument;
    controller.onDrawerOpenAnyRecord = openAnyRecord;
    controller.onDrawerOpenFullTask = openFullTask;
    controller.onDrawerTaskAction = runTaskAction;
    controller.onDrawerMutate = refresh;
}

export class TaskListController extends ListController {
    static template = "sol_laboratory.TaskListView";
    static components = {
        ...ListController.components,
        TaskDrawer,
    };

    setup() {
        super.setup();
        attachTaskDrawer(
            this,
            () => collectLoadedIds(this.model.root),
            () => this.model.root.load(),
        );
    }

    evalViewModifier(modifier) {
        return evalWithSelection(this.model.root, modifier);
    }

    async openRecord(record) {
        if (record?.resId) {
            this.openDrawer(record.resId);
            return;
        }
        return super.openRecord(record);
    }
}

export class TaskKanbanController extends KanbanController {
    static template = "sol_laboratory.TaskKanbanView";
    static components = {
        ...KanbanController.components,
        TaskDrawer,
    };

    setup() {
        super.setup();
        attachTaskDrawer(
            this,
            () => collectLoadedIds(this.model.root),
            () => this.model.root.load(),
        );
    }

    evalViewModifier(modifier) {
        return evalWithSelection(this.model.root, modifier);
    }

    async openRecord(record) {
        if (record?.resId) {
            this.openDrawer(record.resId);
            return;
        }
        return super.openRecord(record);
    }
}

export class TaskCalendarController extends CalendarController {
    static template = "sol_laboratory.TaskCalendarView";
    static components = {
        ...CalendarController.components,
        TaskDrawer,
    };

    setup() {
        super.setup();
        attachTaskDrawer(
            this,
            () => Object.values(this.model.records || {}).map((r) => r.id).filter(Boolean),
            () => this.model.load(),
        );
    }

    async editRecord(record, context = {}) {
        if (record?.id) {
            this.openDrawer(record.id);
            return;
        }
        return super.editRecord(record, context);
    }
}

export class TaskTimelineController extends TimelineController {
    static template = "sol_laboratory.TaskTimelineView";
    static components = {
        ...TimelineController.components,
        TaskDrawer,
    };

    setup() {
        super.setup();
        attachTaskDrawer(
            this,
            () =>
                (this.model.data?.rows || [])
                    .flatMap((row) => row.items || [])
                    .flatMap((item) => (item.members ? item.members.map((m) => m.recordId) : [item.recordId]))
                    .filter(Boolean),
            () => this.model.reload(),
        );
    }

    async openRecord(resId) {
        if (resId) {
            this.openDrawer(resId);
            return;
        }
        return super.openRecord(resId);
    }
}

registry.category("views").add("medilab_task_list", {
    ...listView,
    Controller: TaskListController,
});

registry.category("views").add("medilab_task_kanban", {
    ...kanbanView,
    Controller: TaskKanbanController,
});

registry.category("views").add("medilab_task_calendar", {
    ...calendarView,
    Controller: TaskCalendarController,
});

registry.category("views").add("medilab_task_timeline", {
    ...timelineView,
    Controller: TaskTimelineController,
});
