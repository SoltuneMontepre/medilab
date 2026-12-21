import { Component, markup, onWillUpdateProps, proxy, useProps } from "@odoo/owl";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { computeAvatarTone } from "./task_widgets";

const { DateTime } = luxon;

const TASK_MODEL = "medilab.task";

const STATUS_TONES = {
    open: "warning",
    assigned: "info",
    in_progress: "primary",
    done: "success",
    cancelled: "danger",
};

const STATUS_ICONS = {
    open: "radio_button_unchecked",
    assigned: "person",
    in_progress: "hourglass_top",
    done: "check_circle",
    cancelled: "cancel",
};

function parseMoment(value, tz) {
    if (!value) {
        return null;
    }
    const dt = deserializeDateTime(value);
    return tz ? dt.setZone(tz) : dt;
}

function formatDateTimeShort(dt) {
    if (!dt) {
        return "";
    }
    return dt.toLocaleString({
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
    });
}

function formatInterval(start, end, now) {
    if (!start) {
        return "";
    }
    const today = now.startOf("day");
    const dayPrefix = (moment) => {
        if (moment.hasSame(today, "day")) {
            return _t("Today %s", moment.toFormat("HH:mm"));
        }
        if (moment.hasSame(today.plus({ days: 1 }), "day")) {
            return _t("Tomorrow %s", moment.toFormat("HH:mm"));
        }
        return formatDateTimeShort(moment);
    };
    const startLabel = dayPrefix(start);
    if (!end || end <= start) {
        return startLabel;
    }
    if (end.hasSame(start, "day")) {
        return `${startLabel} – ${end.toFormat("HH:mm")}`;
    }
    return `${startLabel} – ${dayPrefix(end)}`;
}

function formatDueInfo(deadlineAt, isFinal, now) {
    if (!deadlineAt) {
        return { text: "", full: "", tone: "muted", overdue: false };
    }
    const full = formatDateTimeShort(deadlineAt);
    const today = now.startOf("day");
    const diffDays = Math.floor(deadlineAt.startOf("day").diff(today, "days").days);

    if (isFinal) {
        return { text: full, full, tone: "muted", overdue: false };
    }
    if (deadlineAt < now) {
        const hoursLate = Math.max(1, Math.round(now.diff(deadlineAt, "hours").hours));
        const lateDays = Math.abs(diffDays);
        const text =
            lateDays >= 1
                ? lateDays === 1
                    ? _t("1d overdue")
                    : _t("%sd overdue", lateDays)
                : _t("%sh overdue", hoursLate);
        return { text, full, tone: "danger", overdue: true };
    }
    if (diffDays === 0) {
        return { text: _t("Today %s", deadlineAt.toFormat("HH:mm")), full, tone: "warning", overdue: false };
    }
    if (diffDays === 1) {
        return { text: _t("Tomorrow %s", deadlineAt.toFormat("HH:mm")), full, tone: "warning", overdue: false };
    }
    return { text: full, full, tone: "muted", overdue: false };
}

export class TaskDrawer extends Component {
    static template = "sol_laboratory.TaskDrawer";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = proxy({
            loading: true,
            error: null,
            detail: null,
            editingTitle: false,
            titleDraft: "",
            editingNote: false,
            noteDraft: "",
            commentDraft: "",
            postingComment: false,
            confirmCancel: false,
            busyAction: false,
        });
        this.loadDetail(this.props.taskId);
        onWillUpdateProps((nextProps) => {
            if (nextProps.taskId !== this.props.taskId) {
                this.resetInlineState();
                this.loadDetail(nextProps.taskId);
            } else if (nextProps.refreshToken !== this.props.refreshToken) {
                this.loadDetail(nextProps.taskId, { silent: true });
            }
        });
    }

    resetInlineState() {
        this.state.editingTitle = false;
        this.state.editingNote = false;
        this.state.confirmCancel = false;
        this.state.commentDraft = "";
    }

    async loadDetail(taskId, { silent = false } = {}) {
        if (!taskId) {
            return;
        }
        if (!silent) {
            this.state.loading = true;
        }
        this.state.error = null;
        try {
            const raw = await this.orm.call(TASK_MODEL, "get_task_drawer_data", [taskId]);
            if (taskId !== this.props.taskId) {
                return;
            }
            this.state.detail = this.enrichDetail(raw);
        } catch (error) {
            this.state.error = error.data?.message || error.message || _t("Could not load task details.");
        } finally {
            this.state.loading = false;
        }
    }

    enrichDetail(raw) {
        const tz = raw.tz || "UTC";
        const now = parseMoment(raw.now, tz) || DateTime.local();
        const deadlineAt = parseMoment(raw.deadline, tz);
        const plannedStartAt = parseMoment(raw.planned_start, tz);
        const plannedEndAt = parseMoment(raw.planned_end, tz);
        const doneAt = parseMoment(raw.done_at, tz);
        const createdAt = parseMoment(raw.create_date, tz);
        const isFinal = raw.status === "done" || raw.status === "cancelled";

        let proposed = null;
        if (raw.proposed_slot) {
            const pStart = parseMoment(raw.proposed_slot.start, tz);
            const pEnd = parseMoment(raw.proposed_slot.end, tz);
            const pPrev = parseMoment(raw.proposed_slot.previous_start, tz);
            proposed = {
                ...raw.proposed_slot,
                windowText: formatInterval(pStart, pEnd, now),
                prevText: pPrev ? formatDateTimeShort(pPrev) : "",
            };
        }

        const bookings = (raw.bookings || []).map((booking) => {
            const bStart = parseMoment(booking.starts_at, tz);
            const bEnd = parseMoment(booking.ends_at, tz);
            const tones = {
                proposed: "warning",
                scheduled: "info",
                in_progress: "primary",
                done: "success",
                cancelled: "muted",
            };
            return {
                ...booking,
                windowText: formatInterval(bStart, bEnd, now),
                tone: tones[booking.status] || "muted",
            };
        });

        const results = (raw.results || []).map((res) => {
            const enteredAt = parseMoment(res.entered_at, tz);
            const tones = {
                draft: "muted",
                requested: "warning",
                approved: "success",
                rejected: "danger",
            };
            return {
                ...res,
                enteredText: enteredAt ? formatDateTimeShort(enteredAt) : "",
                tone: tones[res.status] || "info",
            };
        });

        const activities = (raw.activities || []).map((act) => {
            const dt = parseMoment(act.date, tz);
            return {
                ...act,
                avatarTone: computeAvatarTone(act.author),
                timeText: dt ? formatDateTimeShort(dt) : "",
            };
        });

        return {
            ...raw,
            taskCode: raw.task_code || (raw.id ? `TSK-${String(raw.id).padStart(4, "0")}` : ""),
            assigneeTone: computeAvatarTone(raw.assignee_name),
            statusTone: STATUS_TONES[raw.status] || "muted",
            statusIcon: STATUS_ICONS[raw.status] || "circle",
            dueInfo: formatDueInfo(deadlineAt, isFinal, now),
            scheduleText: formatInterval(plannedStartAt, plannedEndAt, now),
            doneText: doneAt ? formatDateTimeShort(doneAt) : "",
            createdText: createdAt ? formatDateTimeShort(createdAt) : "",
            proposed,
            bookings,
            results,
            activities,
            // Built and escaped by the server from master data.
            standardsHtml: raw.standards_html ? markup(raw.standards_html) : "",
        };
    }

    get detail() {
        return this.state.detail;
    }

    startEditTitle() {
        if (!this.detail?.actions.edit) {
            return;
        }
        this.state.titleDraft = this.detail.raw_name || this.detail.title;
        this.state.editingTitle = true;
    }

    async saveTitle() {
        const clean = (this.state.titleDraft || "").trim();
        if (!clean) {
            return;
        }
        this.state.busyAction = true;
        try {
            const updated = await this.orm.call(TASK_MODEL, "update_drawer_task", [
                this.props.taskId,
                { name: clean },
            ]);
            this.state.detail = this.enrichDetail(updated);
            this.state.editingTitle = false;
            this.props.onMutate?.();
        } finally {
            this.state.busyAction = false;
        }
    }

    startEditNote() {
        if (!this.detail?.actions.edit) {
            return;
        }
        this.state.noteDraft = this.detail.note || "";
        this.state.editingNote = true;
    }

    async saveNote() {
        this.state.busyAction = true;
        try {
            const updated = await this.orm.call(TASK_MODEL, "update_drawer_task", [
                this.props.taskId,
                { note: this.state.noteDraft || false },
            ]);
            this.state.detail = this.enrichDetail(updated);
            this.state.editingNote = false;
            this.props.onMutate?.();
        } finally {
            this.state.busyAction = false;
        }
    }

    openBooking(bk) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "medilab.machine.booking",
            res_id: bk.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openBookingCalendar(bk) {
        const domain = bk.machine_id ? [["machine_id", "=", bk.machine_id]] : [["id", "=", bk.id]];
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Machine Calendar"),
            res_model: "medilab.machine.booking",
            view_mode: "calendar,list,form",
            views: [
                [false, "calendar"],
                [false, "list"],
                [false, "form"],
            ],
            domain,
            target: "current",
        });
    }

    async submitComment() {
        const body = (this.state.commentDraft || "").trim();
        if (!body || this.state.postingComment) {
            return;
        }
        this.state.postingComment = true;
        try {
            const updated = await this.orm.call(TASK_MODEL, "post_drawer_comment", [this.props.taskId, body]);
            this.state.detail = this.enrichDetail(updated);
            this.state.commentDraft = "";
            this.notification.add(_t("Comment posted."), { type: "success" });
        } finally {
            this.state.postingComment = false;
        }
    }

    onCommentKeydown(event) {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
            event.preventDefault();
            this.submitComment();
        }
    }

    async toggleStep(step) {
        await this.orm.call("medilab.sample.test.step", "action_toggle_done", [[step.id]]);
        await this.loadDetail(this.props.taskId, { silent: true });
    }

    async triggerAction(actionKey) {
        if (actionKey === "cancel" && !this.state.confirmCancel) {
            this.state.confirmCancel = true;
            return;
        }
        this.state.confirmCancel = false;
        this.state.busyAction = true;
        try {
            await this.props.onTaskAction(this.detail, actionKey);
            await this.loadDetail(this.props.taskId, { silent: true });
        } finally {
            this.state.busyAction = false;
        }
    }
}
