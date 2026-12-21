import { Component, useProps } from "@odoo/owl";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

const { DateTime } = luxon;
const TASK_MODEL = "medilab.task";
const AVATAR_PALETTE_COUNT = 5;

const STATUS_META = {
    open: { tone: "open", icon: "radio_button_unchecked" },
    assigned: { tone: "assigned", icon: "person" },
    in_progress: { tone: "in_progress", icon: "hourglass_top" },
    done: { tone: "done", icon: "check_circle" },
    cancelled: { tone: "cancelled", icon: "cancel" },
};

export function computeInitials(name) {
    const parts = (name || "").trim().split(/\s+/).filter(Boolean);
    if (!parts.length) {
        return "";
    }
    if (parts.length === 1) {
        return parts[0].slice(0, 2).toUpperCase();
    }
    return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function computeAvatarTone(name) {
    const clean = (name || "").trim();
    if (!clean) {
        return "o_ml_tw_av_0";
    }
    let hash = 0;
    for (let idx = 0; idx < clean.length; idx++) {
        hash = (hash * 31 + clean.charCodeAt(idx)) >>> 0;
    }
    return `o_ml_tw_av_${hash % AVATAR_PALETTE_COUNT}`;
}

function toUserDateTime(value) {
    if (!value) {
        return null;
    }
    let dt = null;
    if (DateTime.isDateTime(value)) {
        dt = value;
    } else if (typeof value === "string") {
        dt = deserializeDateTime(value);
    }
    if (!dt || !dt.isValid) {
        return null;
    }
    return user.tz ? dt.setZone(user.tz) : dt;
}

function formatFullDateTime(dt) {
    if (!dt) {
        return "";
    }
    return dt.toLocaleString({
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
    });
}

function formatShortDateTime(dt) {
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

// Unique Task ID + Primary task title + supporting inline context (Category has its own dedicated column).
export class TaskHierarchyField extends Component {
    static template = "sol_laboratory.TaskHierarchyField";
    props = useProps();

    get taskCode() {
        const data = this.props.record.data;
        if (data.task_code) {
            return data.task_code;
        }
        const resId = this.props.record.resId;
        return typeof resId === "number" && resId > 0 ? `TSK-${String(resId).padStart(4, "0")}` : "";
    }

    get title() {
        const data = this.props.record.data;
        return data.display_title || data[this.props.name] || "";
    }

    get contextMeta() {
        return this.props.record.data.display_context || "";
    }

    get isFinished() {
        const st = this.props.record.data.status;
        return st === "done" || st === "cancelled";
    }
}

registry.category("fields").add("medilab_task_hierarchy", {
    component: TaskHierarchyField,
    supportedTypes: ["char"],
});

// Dedicated Category / Task Type pill column widget.
export class TaskCategoryField extends Component {
    static template = "sol_laboratory.TaskCategoryField";
    props = useProps();

    get label() {
        const val = this.props.record.data[this.props.name];
        if (!val) {
            return "";
        }
        if (typeof val === "object" && "display_name" in val) {
            return val.display_name || "";
        }
        if (Array.isArray(val)) {
            return val[1] || "";
        }
        return String(val);
    }
}

registry.category("fields").add("medilab_task_category", {
    component: TaskCategoryField,
    supportedTypes: ["many2one", "char"],
});

// Generic clickable Related Business Object reference chip (never hardcoded to specific models).
export class TaskDocumentBadgeField extends Component {
    static template = "sol_laboratory.TaskDocumentBadgeField";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
    }

    get code() {
        return this.props.record.data[this.props.name] || "";
    }

    get modelLabel() {
        return this.props.record.data.document_ref_type || "";
    }

    get icon() {
        return this.props.record.data.document_ref_icon || "description";
    }

    get tooltipText() {
        return this.modelLabel ? `${this.modelLabel} · ${this.code}` : this.code;
    }

    async onOpenDocument() {
        const resId = this.props.record.resId;
        if (!resId) {
            return;
        }
        const actionDesc = await this.orm.call(TASK_MODEL, "action_open_document", [[resId]]);
        if (actionDesc && typeof actionDesc === "object") {
            await this.action.doAction(actionDesc);
        }
    }
}

registry.category("fields").add("medilab_task_document", {
    component: TaskDocumentBadgeField,
    supportedTypes: ["char"],
});

// Compact assignee display with deterministic circular initials avatar or subtle Unassigned state.
export class TaskAssigneeField extends Component {
    static template = "sol_laboratory.TaskAssigneeField";
    props = useProps();

    get personName() {
        const val = this.props.record.data[this.props.name];
        if (!val) {
            return "";
        }
        if (typeof val === "object" && "display_name" in val) {
            return val.display_name || "";
        }
        if (Array.isArray(val)) {
            return val[1] || "";
        }
        return String(val);
    }

    get initials() {
        return computeInitials(this.personName);
    }

    get avatarToneClass() {
        return computeAvatarTone(this.personName);
    }
}

registry.category("fields").add("medilab_task_assignee", {
    component: TaskAssigneeField,
    supportedTypes: ["many2one"],
});

// Semantic status pill distinguishing Open, Assigned, In progress, Done and Cancelled at a glance.
export class TaskStatusField extends Component {
    static template = "sol_laboratory.TaskStatusField";
    props = useProps();

    get statusKey() {
        return this.props.record.data[this.props.name] || "open";
    }

    get statusLabel() {
        const key = this.statusKey;
        const fieldDef = this.props.record.fields?.[this.props.name];
        const selection = fieldDef?.selection || [];
        const match = selection.find(([val]) => val === key);
        return match ? match[1] : key;
    }

    get meta() {
        return STATUS_META[this.statusKey] || STATUS_META.open;
    }
}

registry.category("fields").add("medilab_task_status", {
    component: TaskStatusField,
    supportedTypes: ["selection"],
});

// Urgency-aware deadline field: red pill when overdue, amber pill when due today, calm text when upcoming.
export class TaskDeadlineField extends Component {
    static template = "sol_laboratory.TaskDeadlineField";
    props = useProps();

    get info() {
        const st = this.props.record.data.status;
        if (st === "done" || st === "cancelled") {
            return null;
        }
        const dt = toUserDateTime(this.props.record.data[this.props.name]);
        if (!dt) {
            return null;
        }
        const now = user.tz ? DateTime.local().setZone(user.tz) : DateTime.local();
        const today = now.startOf("day");
        const diffDays = Math.floor(dt.startOf("day").diff(today, "days").days);
        const full = formatFullDateTime(dt);

        if (dt < now) {
            const lateDays = Math.abs(diffDays);
            const hoursLate = Math.max(1, Math.round(now.diff(dt, "hours").hours));
            const label =
                lateDays >= 1
                    ? lateDays === 1
                        ? _t("1d overdue")
                        : _t("%sd overdue", lateDays)
                    : _t("%sh overdue", hoursLate);
            return { label, full, tone: "overdue", icon: "error" };
        }
        if (diffDays === 0) {
            return {
                label: _t("Today, %s", dt.toFormat("HH:mm")),
                full,
                tone: "today",
                icon: "schedule",
            };
        }
        if (diffDays === 1) {
            return {
                label: _t("Tomorrow"),
                full,
                tone: "soon",
                icon: "",
            };
        }
        if (diffDays <= 14) {
            return {
                label: _t("In %s days", diffDays),
                full,
                tone: "upcoming",
                icon: "",
            };
        }
        return {
            label: dt.toLocaleString({ month: "short", day: "numeric" }),
            full,
            tone: "upcoming",
            icon: "",
        };
    }
}

registry.category("fields").add("medilab_task_deadline", {
    component: TaskDeadlineField,
    supportedTypes: ["datetime", "date"],
});

// Clean emerald completion timestamp for Finished Tasks activity history.
export class TaskCompletedField extends Component {
    static template = "sol_laboratory.TaskCompletedField";
    props = useProps();

    get formatted() {
        const dt = toUserDateTime(this.props.record.data[this.props.name]);
        return formatShortDateTime(dt);
    }

    get fullTooltip() {
        const dt = toUserDateTime(this.props.record.data[this.props.name]);
        return formatFullDateTime(dt);
    }
}

registry.category("fields").add("medilab_task_completed", {
    component: TaskCompletedField,
    supportedTypes: ["datetime"],
});

// When the task was created: relative for the last day, then its date; the full timestamp on hover.
export class TaskCreatedField extends Component {
    static template = "sol_laboratory.TaskCreatedField";
    props = useProps();

    get dateTime() {
        return toUserDateTime(this.props.record.data[this.props.name]);
    }

    get formatted() {
        const dt = this.dateTime;
        if (!dt) {
            return "";
        }
        const hours = DateTime.now().diff(dt, "hours").hours;
        return hours < 24 ? dt.toRelative() : formatShortDateTime(dt);
    }

    get fullTooltip() {
        return formatFullDateTime(this.dateTime);
    }
}

registry.category("fields").add("medilab_task_created", {
    component: TaskCreatedField,
    supportedTypes: ["datetime"],
});
