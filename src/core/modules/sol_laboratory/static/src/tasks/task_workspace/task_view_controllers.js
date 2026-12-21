import { onMounted, onWillUnmount, proxy, useEffect } from "@odoo/owl";
import { deserializeDate, formatDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { browser } from "@web/core/browser/browser";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { CalendarController } from "@web/views/calendar/calendar_controller";
import { calendarView } from "@web/views/calendar/calendar_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { listView } from "@web/views/list/list_view";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { TimelineController } from "../../views/timeline/timeline_controller";
import { timelineView } from "../../views/timeline/timeline_view";
import { TaskDrawer } from "./task_drawer";

const { DateTime } = luxon;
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
        selection_can_confirm_receipt: rows.some((row) => row.can_confirm_handover_receipt),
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
        if (actionKey === "claim") {
            // The server answers with the notice and My Tasks, which lists the claimed task first.
            await action.doAction(res);
            return;
        }
        if (res && typeof res === "object") {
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

const TEST_REQUEST_FIELD = "test_request_id";
const TEST_REQUEST_MODEL = "medilab.test.request";
const REQUEST_ORDER_KEY = "request_group_order";
const REQUEST_ORDER_STORAGE = "sol_laboratory.task_request_group_order";
const REQUEST_ORDERS = ["recent", "urgent", "oldest"];

// A test request's tasks list under a row that tells how many of its tasks are done, counting the done ones a filter
// hides, how many wait for the person, when the request is due and when it was made, and opens the request: as a group
// while grouped by test request, or above the request's tasks next to each other in a list that is not grouped.
export class TaskListRenderer extends ListRenderer {
    static groupRowTemplate = "sol_laboratory.TaskListRenderer.GroupRow";
    static rowsTemplate = "sol_laboratory.TaskListRenderer.Rows";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.requestSummary = proxy({});
        this.foldedRuns = proxy({});
        let loadedKey = "";
        useEffect(() => {
            const key = this.requestKey();
            if (key && key !== loadedKey) {
                loadedKey = key;
                void this.loadRequestSummary([...new Set(this.shownRequests().map((shown) => shown.id))]);
            }
        });
    }

    // The requests whose rows the list shows, with the tasks under each.
    shownRequests() {
        const collect = (list) => {
            if (!list) {
                return [];
            }
            if (list.isGrouped) {
                return (list.groups || []).flatMap((group) =>
                    group.groupByField?.name === TEST_REQUEST_FIELD && group.value
                        ? [{ id: group.value, count: group.count, records: group.list?.records || [] }]
                        : collect(group.list)
                );
            }
            return Object.values(this.requestRuns(list)).filter((run) => run.first);
        };
        return collect(this.props.list);
    }

    // The runs of two or more tasks of one request next to each other: {record id: {id, name, first, records}}.
    requestRuns(list) {
        if (list.orderBy?.length) {
            return {};
        }
        const records = list.records || [];
        const key = records.map((record) => `${record.id}:${record.data[TEST_REQUEST_FIELD]?.id || ""}`).join(",");
        this.runsCache ||= new WeakMap();
        const cached = this.runsCache.get(list);
        if (cached?.key === key) {
            return cached.runs;
        }
        const runs = {};
        let start = 0;
        while (start < records.length) {
            const requestId = records[start].data[TEST_REQUEST_FIELD]?.id;
            let end = start + 1;
            if (requestId) {
                while (end < records.length && records[end].data[TEST_REQUEST_FIELD]?.id === requestId) {
                    end++;
                }
            }
            if (end - start > 1) {
                const run = {
                    id: requestId,
                    name: records[start].data[TEST_REQUEST_FIELD].display_name,
                    records: records.slice(start, end),
                };
                run.records.forEach((record, index) => {
                    runs[record.id] = { ...run, first: index === 0, last: index === end - start - 1 };
                });
            }
            start = end;
        }
        this.runsCache.set(list, { key, runs });
        return runs;
    }

    isRunFolded(run) {
        return Boolean(this.foldedRuns[run.id]);
    }

    isRunSelected(run) {
        return Boolean(run.records?.length && run.records.every((record) => record.selected));
    }

    toggleRunSelection(run) {
        const select = !this.isRunSelected(run);
        for (const record of run.records || []) {
            if (record.selected !== select) {
                record.toggleSelection(select);
            }
        }
    }

    toggleRun(run) {
        this.foldedRuns[run.id] = !this.foldedRuns[run.id];
    }

    onRunKeydown(ev, run) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.toggleRun(run);
        }
    }

    // Changes when a request's rows or a status in them change, so the counts follow the list's actions.
    requestKey() {
        return this.shownRequests()
            .map((shown) => `${shown.id}:${shown.records.map((record) => record.data.status).join("")}`)
            .join(",");
    }

    async loadRequestSummary(ids) {
        Object.assign(this.requestSummary, await this.orm.call(TASK_MODEL, "test_request_summary", [ids]));
    }

    getRowClass(record) {
        const run = this.requestRuns(this.props.list)[record.id];
        const classes = [super.getRowClass(record)];
        if (run) {
            classes.push("o_ml_tw_req_member");
            if (run.last) {
                classes.push("o_ml_tw_req_member_last");
            }
        }
        return classes.join(" ");
    }

    groupRequestInfo(group) {
        if (group.groupByField?.name !== TEST_REQUEST_FIELD || !group.value) {
            return null;
        }
        return this.requestInfo(group.value, group.displayName);
    }

    requestInfo(requestId, name) {
        const summary = this.requestSummary[requestId];
        if (!summary) {
            return null;
        }
        const today = DateTime.now().startOf("day");
        const due = summary.due ? deserializeDate(summary.due) : null;
        const dueDays = due ? Math.round(due.diff(today, "days").days) : null;
        let dueText = "";
        let dueTone = "upcoming";
        let dueIcon = "event";
        if (due && dueDays < 0) {
            dueText = _t("Overdue %s days", -dueDays);
            dueTone = "overdue";
            dueIcon = "error";
        } else if (due && dueDays === 0) {
            dueText = _t("Due today");
            dueTone = "today";
            dueIcon = "schedule";
        } else if (due) {
            dueText = _t("Due in %s days", dueDays);
            dueTone = dueDays <= 2 ? "soon" : "upcoming";
        }
        const percent = summary.total ? Math.round((summary.done / summary.total) * 100) : 0;
        const requested = summary.requested ? deserializeDate(summary.requested) : null;
        return {
            id: requestId,
            name: summary.name || name,
            done: summary.done,
            total: summary.total,
            percent,
            complete: summary.total > 0 && summary.done === summary.total,
            progressLabel: _t("%(done)s/%(total)s done", { done: summary.done, total: summary.total }),
            dueText,
            dueTone,
            dueIcon,
            dueFull: due ? _t("Expected return %s", formatDate(due)) : "",
            requested: requested ? requested.toFormat("dd/MM") : "",
            requestedFull: requested ? _t("Requested %s", formatDate(requested)) : "",
            waiting: summary.waiting,
            waitingLabel: _t("%s waiting for you", summary.waiting),
            canOpen: summary.can_open,
            openLabel: _t("Open %s", summary.name || name),
        };
    }

    openRequest(requestId) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: TEST_REQUEST_MODEL,
            res_id: requestId,
            views: [[false, "form"]],
        });
    }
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
        const stored = browser.localStorage.getItem(REQUEST_ORDER_STORAGE);
        this.requestOrder = proxy({ value: REQUEST_ORDERS.includes(stored) ? stored : REQUEST_ORDERS[0] });
        // Every load, including the search's, carries the Requests option the person chose.
        const load = this.model.load.bind(this.model);
        this.model.load = (params = {}) => {
            const context = params.context || this.model.config?.context || {};
            return load({ ...params, context: { ...context, [REQUEST_ORDER_KEY]: this.requestOrder.value } });
        };
    }

    // Without a default order of its own, the list keeps the requests' order instead of the latest changed first.
    get modelParams() {
        const params = super.modelParams;
        if (!this.archInfo.defaultOrder?.length) {
            params.defaultOrderBy = [];
        }
        return params;
    }

    get requestOrderOptions() {
        return [
            { value: "recent", label: _t("Newest"), icon: "schedule" },
            { value: "urgent", label: _t("Most urgent"), icon: "priority_high" },
            { value: "oldest", label: _t("Oldest"), icon: "history" },
        ];
    }

    // Grouped by test request, or not grouped: where the requests' order applies.
    get showsRequestOrder() {
        const groupBy = this.model.root?.groupBy || [];
        return !groupBy.length || groupBy[0].split(":")[0] === TEST_REQUEST_FIELD;
    }

    // A column the person sorts by replaces the requests' order until they choose one again.
    get requestOrderActive() {
        return Boolean(this.model.root?.groupBy?.length) || !this.model.root?.orderBy?.length;
    }

    async setRequestOrder(value) {
        if (value === this.requestOrder.value && this.requestOrderActive) {
            return;
        }
        this.requestOrder.value = value;
        browser.localStorage.setItem(REQUEST_ORDER_STORAGE, value);
        this.model.config.orderBy = [];
        await this.model.load();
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
    Renderer: TaskListRenderer,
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
