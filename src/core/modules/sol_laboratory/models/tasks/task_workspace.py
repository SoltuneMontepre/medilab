import re
from datetime import UTC
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import html2plaintext
from odoo.tools.misc import format_datetime

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_IR_MODEL,
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_PORTION,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES
from odoo.addons.sol_laboratory.constants.xml_ids import (
    AUDIT_READ_GROUP,
    LABORATORY_FILES_GROUP,
    TEST_REPORT_READER_GROUP,
    TEST_RESULT_READER_GROUP,
)
from odoo.addons.sol_laboratory.services.document_code import document_code
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_laboratory.services.record_id import persisted_id

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskWorkspaceBase
else:
    TaskWorkspaceBase = object

ACTIVITY_LIMIT = 40

# Generic action-verb icons (verified against Odoo's bundled Material Symbols subset) for related records.
ACTION_ICONS = {
    "test": "science",
    "enter_result": "science",
    "collect": "local_shipping",
    "start_collection": "local_shipping",
    "hand_over": "swap_horiz",
    "receive": "inventory_2",
    "dispose": "inventory_2",
    "sign": "edit",
    "start_delivery": "send",
    "post": "receipt_long",
    "quote": "receipt_long",
    "follow_up": "schedule",
    "revise": "edit",
    "confirm_order": "assignment",
    "confirm_payment": "payments",
    "answer": "forum",
    "decide": "gavel",
    "review_priority": "flag",
    "complete_setup": "tune",
    "decide_move": "sync_alt",
    "review_overrun": "timer",
    "assess_interruption": "checklist",
    "request_recollection": "autorenew",
    "review_retention": "folder",
}

SEQUENCE_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9./_-]{0,31}$")
TASK_CODE_DIGITS_RE = re.compile(r"^(?:tsk[-_\s]*)?#?0*(\d+)$", re.IGNORECASE)


def _format_task_code(task_id: int) -> str:
    return f"TSK-{task_id:04d}" if task_id else ""


def _extract_record_code(sudo_doc) -> str:
    """Return a compact, non-sensitive document code across custom and standard Odoo models."""
    code = document_code(sudo_doc)
    if code:
        return code
    name_field = sudo_doc._fields.get("name")
    if name_field is not None and name_field.type == "char":
        candidate = str(sudo_doc["name"] or "").strip()
        if candidate and any(ch.isdigit() for ch in candidate) and SEQUENCE_CODE_RE.fullmatch(candidate):
            return candidate
    return ""


def _initials(name: str) -> str:
    parts = [part for part in (name or "").strip().split() if part]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return f"{parts[0][0]}{parts[-1][0]}".upper()


def _split_task_title(raw_name: str, category: str, doc_identifier: str, doc_display: str) -> tuple[str, bool]:
    """Separate the primary task title from its category and related object identifier without duplicating either."""
    title = (raw_name or "").strip()
    for prefix in (doc_identifier, category):
        clean_prefix = (prefix or "").strip()
        if clean_prefix and title.startswith(f"{clean_prefix}: "):
            remainder = title[len(clean_prefix) + 2 :].strip()
            if remainder:
                title = remainder
    clean_doc = (doc_identifier or "").strip()
    if clean_doc and title.endswith(f": {clean_doc}"):
        head = title[: -(len(clean_doc) + 2)].strip()
        if head:
            title = head
    if clean_doc and title in {clean_doc, doc_display} and category:
        title = category
    show_category = bool(category and title.casefold() != category.casefold())
    return title or category or doc_identifier, show_category


def _document_subject(document) -> list[str]:
    """What a task's document is about, so tasks of one type tell apart: the sample's name or type and the customer."""
    sample = _first_record(document, ("sample_id",)) if document._name != MODEL_SAMPLE else document
    parts = []
    if sample:
        parts.append(sample.customer_sample_name or sample.sample_type_id.display_name or "")
    customer = _first_record(
        document,
        ("customer_id",),
        ("partner_id",),
        ("request_id", "customer_id"),
        ("sample_id", "request_id", "customer_id"),
        ("order_id", "partner_id"),
    )
    if customer:
        parts.append(customer.display_name or "")
    return [part for part in parts if part]


def _first_record(document, *paths):
    """The record the first path that applies to the document leads to, or an empty value."""
    for path in paths:
        field = document._fields.get(path[0])
        if field and field.type == "many2one":
            record = document.mapped(".".join(path))
            if record:
                return record[:1]
    return None


# Nhiệm Vụ: structured hierarchy fields, generic related-record metadata and side-drawer details for task views.
class TaskWorkspace(models.Model, TaskWorkspaceBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # Compact unique task identifier (TSK-0042) to distinguish tasks with similar titles.
        task_code = fields.Char(string="Task ID", compute="_compute_task_code", search="_search_task_code")
        # Primary task title separated from its category and related record code.
        display_title = fields.Char(string="Task", compute="_compute_workspace_display")
        # Secondary task category shown only when it differs from display_title.
        display_category = fields.Char(string="Task Type", compute="_compute_workspace_display")
        # Compact inline metadata summarizing booked equipment, schedule window or location.
        display_context = fields.Char(string="Schedule & Context", compute="_compute_workspace_display")
        # Compact identifier of the related business record, such as a sample code, the code of the portion a sample
        # test uses or an order number.
        document_ref_code = fields.Char(string="Related Record", compute="_compute_workspace_display")
        # Translated model label of the related business record.
        document_ref_type = fields.Char(string="Record Type", compute="_compute_workspace_display")
        # Material Symbol icon name for the related business record.
        document_ref_icon = fields.Char(string="Record Icon", compute="_compute_workspace_display")
        # True when the task links to a business record.
        has_document = fields.Boolean(
            string="Has Related Record", compute="_compute_workspace_display", search="_search_has_document"
        )
        # True when an active task is past its deadline.
        is_overdue = fields.Boolean(string="Overdue", compute="_compute_urgency_flags", search="_search_is_overdue")
        # True when an active task is due today.
        is_due_today = fields.Boolean(
            string="Due Today", compute="_compute_urgency_flags", search="_search_is_due_today"
        )

    def _compute_task_code(self):
        for task in self:
            task.task_code = _format_task_code(task.id if isinstance(task.id, int) else 0)

    def _search_task_code(self, operator, value):
        if operator not in ("=", "!=", "ilike", "like", "not ilike", "not like"):
            return NotImplemented
        raw = str(value or "").strip()
        negate = operator in ("!=", "not ilike", "not like")
        match = TASK_CODE_DIGITS_RE.match(raw)
        if match:
            target_id = int(match.group(1))
            domain = Domain("id", "=", target_id)
            return ~domain if negate else domain
        if raw.upper() in {"TSK", "TSK-"} and operator in ("ilike", "like", "not ilike", "not like"):
            domain = Domain("id", ">", 0)
            return ~domain if negate else domain
        return Domain.TRUE if negate else Domain.FALSE

    @api.depends(
        "name",
        "type_id",
        "type_id.name",
        "document_model",
        "document_id",
        "action",
        "planned_start",
        "planned_end",
        "booked_machine_id",
        "location_display",
        "status",
    )
    def _compute_workspace_display(self):
        documents = self._workspace_documents(self)
        for task in self:
            doc = documents.get(task.id)
            raw_name = task.name or ""
            category = task.type_id.name or ""
            doc_code = doc["identifier"] if doc else ""
            doc_display = doc["display_name"] if doc else ""
            title, show_category = _split_task_title(raw_name, category, doc_code, doc_display)
            extra = [part for part in (doc["subject"] if doc else []) if part.casefold() not in title.casefold()]
            if extra:
                title = " · ".join([title, *extra])

            context_parts = []
            if task.booked_machine_id:
                context_parts.append(task.booked_machine_id.display_name or "")
            if task.planned_start and task.status not in FINAL_STATUSES:
                context_parts.append(self._short_schedule_label(task))
            if task.location_display:
                context_parts.append(task.location_display)

            task.display_title = title
            task.display_category = category if show_category else False
            task.display_context = " · ".join(part for part in context_parts if part) or False
            task.document_ref_code = doc["reference"] if doc else False
            task.document_ref_type = doc["model_label"] if doc else False
            task.document_ref_icon = doc["icon"] if doc else False
            task.has_document = bool(doc)

    def _short_schedule_label(self, task) -> str:
        start = task.planned_start
        if not start:
            return ""
        start_text = format_datetime(self.env, start, dt_format="MMM d, HH:mm")
        if task.planned_end and task.planned_end > start:
            tz = ZoneInfo(self.env.user.tz or self.env.company.tz or "UTC")
            same_day = (
                start.replace(tzinfo=UTC).astimezone(tz).date()
                == task.planned_end.replace(tzinfo=UTC).astimezone(tz).date()
            )
            end_text = (
                format_datetime(self.env, task.planned_end, dt_format="HH:mm")
                if same_day
                else format_datetime(self.env, task.planned_end, dt_format="MMM d, HH:mm")
            )
            return f"{start_text}–{end_text}"
        return start_text

    def _search_has_document(self, operator, value):
        if operator not in ("=", "!=", "in"):
            return NotImplemented
        want = bool(value) if operator == "=" else (not bool(value) if operator == "!=" else (True in value))
        if want:
            return Domain("document_model", "!=", False) & Domain("document_id", "!=", False)
        return Domain("document_model", "=", False) | Domain("document_id", "=", False)

    @api.depends("deadline", "status")
    def _compute_urgency_flags(self):
        now = fields.Datetime.now()
        day_start, day_end = self._today_bounds()
        for task in self:
            deadline = task.deadline
            active = task.status not in FINAL_STATUSES
            task.is_overdue = bool(active and deadline and deadline < now)
            task.is_due_today = bool(active and deadline and day_start <= deadline < day_end and deadline >= now)

    def _search_is_overdue(self, operator, value):
        if operator not in ("=", "!=", "in"):
            return NotImplemented
        want = bool(value) if operator == "=" else (not bool(value) if operator == "!=" else (True in value))
        now = fields.Datetime.now()
        overdue = Domain("status", "not in", FINAL_STATUSES) & Domain("deadline", "<", now)
        return overdue if want else ~overdue

    def _search_is_due_today(self, operator, value):
        if operator not in ("=", "!=", "in"):
            return NotImplemented
        want = bool(value) if operator == "=" else (not bool(value) if operator == "!=" else (True in value))
        now = fields.Datetime.now()
        _day_start, day_end = self._today_bounds()
        due_today = (
            Domain("status", "not in", FINAL_STATUSES)
            & Domain("deadline", ">=", now)
            & Domain("deadline", "<", day_end)
        )
        return due_today if want else ~due_today

    def _workspace_documents(self, tasks):
        """Resolve generic related-object metadata per task in one batch per model without leaking unreadable names."""
        by_model: dict[str, list] = {}
        for task in tasks:
            if task.document_model and task.document_id and task.document_model in self.env:
                by_model.setdefault(task.document_model, []).append(task)
        if not by_model:
            return {}

        ir_models = self.env[MODEL_IR_MODEL].sudo().search([("model", "in", list(by_model))])
        model_labels = {rec.model: rec.name or rec.model for rec in ir_models}

        resolved = {}
        for model_name, model_tasks in by_model.items():
            model_env = dynamic_model(self.env, model_name)
            doc_ids = list({task.document_id for task in model_tasks if task.document_id})
            sudo_records = model_env.sudo().browse(doc_ids).exists()
            existing_by_id = {rec.id: rec for rec in sudo_records}
            readable_ids = (
                set(model_env.browse(list(existing_by_id))._filtered_access("read").ids)
                if model_env.has_access("read")
                else set()
            )
            model_icon = getattr(model_env, "_task_document_icon", None)
            portion_codes = (
                self.env[MODEL_SAMPLE_PORTION]._codes_by_test(list(existing_by_id))
                if model_name == MODEL_SAMPLE_TEST
                else {}
            )

            for task in model_tasks:
                sudo_doc = existing_by_id.get(task.document_id)
                if not sudo_doc:
                    continue
                code = _extract_record_code(sudo_doc)
                readable_display = ""
                if sudo_doc.id and sudo_doc.id in readable_ids:
                    readable_display = str(model_env.browse([sudo_doc.id]).display_name or "")
                identifier = code or readable_display or f"#{sudo_doc.id}"
                icon = str(model_icon or ACTION_ICONS.get(task.action or "", "description"))
                resolved[task.id] = {
                    "model": model_name,
                    "id": sudo_doc.id,
                    "identifier": identifier,
                    "reference": portion_codes.get(sudo_doc.id, identifier),
                    "display_name": readable_display or identifier,
                    "model_label": model_labels.get(model_name, model_name),
                    "icon": icon,
                    "readable": sudo_doc.id in readable_ids,
                    "subject": _document_subject(sudo_doc) if sudo_doc.id in readable_ids else [],
                }
        return resolved

    @api.model
    def get_task_drawer_data(self, task_id: int):
        """Return full detail, optional contextual sections and activity history for the side drawer."""
        task = self.browse(task_id).exists()
        if not task:
            raise UserError(self.env._("This task no longer exists."))
        task.check_access("read")

        status_labels = dict(self._fields["status"]._description_selection(self.env))
        is_testing = bool(task.sudo().filtered_domain(self._testing_domain()))
        doc_map = self._workspace_documents(task)
        doc_info = doc_map.get(task.id)
        may_edit = self._has_permission("edit")

        raw_name = task.name or ""
        category = task.type_id.name or ""
        doc_identifier = doc_info["identifier"] if doc_info else ""
        doc_display = doc_info["display_name"] if doc_info else ""
        title, show_category = _split_task_title(raw_name, category, doc_identifier, doc_display)

        sudo_task = task.sudo()
        assignee = sudo_task.assignee_id
        assignee_name = assignee.name or ""
        department = sudo_task.department_id
        department_name = department.display_name or ""
        status = task.status or "open"
        open_editable = may_edit and task.can_edit and status not in FINAL_STATUSES

        proposed = None
        if task.proposed_start:
            proposed = {
                "start": fields.Datetime.to_string(task.proposed_start),
                "end": fields.Datetime.to_string(task.proposed_end),
                "machine": task.proposed_machine_id.display_name or "",
                "run_size": task.proposed_run_size or 0,
                "previous_start": fields.Datetime.to_string(task.proposed_previous_start),
            }

        can_tick_steps = self.env["medilab.sample.test.step"].has_access("write")
        logged = task.sudo().step_log_ids.sorted("sequence")
        step_rows = (
            [(line.id, line.method_step_id, line.done) for line in logged]
            if logged
            else [(step.id, step, None) for step in task.method_step_ids.sorted("sequence")]
        )
        steps = [
            {
                "id": row_id,
                "sequence": step.sequence,
                "minutes": step.duration_minutes,
                "instruction": step.instruction or "",
                "location": step.location_id.display_name or "",
                "done": done,
                "can_tick": can_tick_steps,
            }
            for row_id, step, done in step_rows
        ]

        bookings = []
        booking_model = self.env[MODEL_MACHINE_BOOKING]
        if booking_model.has_access("read") and task.test_booking_ids:
            booking_statuses = dict(booking_model._fields["status"]._description_selection(self.env))
            readable_bookings = booking_model.browse(task.test_booking_ids.ids)._filtered_access("read")
            bookings = [
                {
                    "id": booking.id,
                    "starts_at": fields.Datetime.to_string(booking.starts_at),
                    "ends_at": fields.Datetime.to_string(booking.ends_at),
                    "machine_id": booking.machine_id.id or False,
                    "machine": booking.machine_id.display_name or "",
                    "person": booking.sudo().person_id.name or "",
                    "booked_by": booking.sudo().booked_by_id.name or "",
                    "status": booking.status or "",
                    "status_label": booking_statuses.get(booking.status or "", booking.status or ""),
                }
                for booking in readable_bookings
            ]

        results = []
        result_model = self.env[MODEL_TEST_RESULT]
        if (
            self.env.user.has_group(TEST_RESULT_READER_GROUP)
            and result_model.has_access("read")
            and task.test_result_ids
        ):
            result_statuses = dict(result_model._fields["status"]._description_selection(self.env))
            readable_results = result_model.browse(task.test_result_ids.ids)._filtered_access("read")
            results = [
                {
                    "id": res.id,
                    "entered_at": fields.Datetime.to_string(res.entered_at),
                    "value_display": res.value_display or "",
                    "conclusion": res.conclusion or "",
                    "status": res.status or "",
                    "status_label": result_statuses.get(res.status or "", res.status or ""),
                    "is_replaced": bool(res.is_replaced),
                }
                for res in readable_results
            ]

        related_links = []
        if is_testing:
            if task.test_request_id and task.test_request_id._filtered_access("read"):
                related_links.append(
                    {
                        "key": "request",
                        "label": self.env._("Test Request"),
                        "value": task.test_request_id.display_name or "",
                        "model": task.test_request_id._name,
                        "id": task.test_request_id.id,
                    }
                )
            if (
                self.env.user.has_group(TEST_REPORT_READER_GROUP)
                and task.test_report_id
                and task.test_report_id._filtered_access("read")
            ):
                related_links.append(
                    {
                        "key": "report",
                        "label": self.env._("Test Report"),
                        "value": task.test_report_id.display_name or "",
                        "model": task.test_report_id._name,
                        "id": task.test_report_id.id,
                    }
                )

        lab_files = None
        if is_testing and self.env.user.has_group(LABORATORY_FILES_GROUP):
            lab_files = {
                "count": task.laboratory_file_count,
                "can_sync": True,
            }

        return {
            "id": task.id,
            "task_code": _format_task_code(persisted_id(task)),
            "title": title,
            "raw_name": raw_name,
            "category": category,
            "show_category": show_category,
            "status": status,
            "status_label": status_labels.get(status, status),
            "tz": self.env.user.tz or self.env.company.tz or "UTC",
            "now": fields.Datetime.to_string(fields.Datetime.now()),
            "department_name": department_name,
            "queue_name": task.queue_name or department_name or "",
            "assignee_name": assignee_name,
            "assignee_initials": _initials(assignee_name) if assignee_name else "",
            "assigned_by_name": sudo_task.assigned_by_id.name or "",
            "deadline": fields.Datetime.to_string(task.deadline),
            "planned_start": fields.Datetime.to_string(task.planned_start),
            "planned_end": fields.Datetime.to_string(task.planned_end),
            "done_at": fields.Datetime.to_string(task.done_at),
            "create_date": fields.Datetime.to_string(task.create_date),
            "location": task.location_display or "",
            "booked_machine": task.booked_machine_id.display_name or "",
            "proposed_slot": proposed,
            "document": doc_info,
            "note": task.note or "",
            "reassign_reason": task.reassign_reason or "",
            "cancel_reason": task.cancel_reason or "",
            "related_links": related_links,
            "lab_files": lab_files,
            "steps": steps,
            "standards_html": task.standards_html or "",
            "is_testing": bool(task.filtered_domain(task._testing_domain())),
            "bookings": bookings,
            "results": results,
            "activities": self._drawer_activities(task),
            "can_comment": True,
            "actions": {
                "claim": bool(task.in_my_queue),
                "start": bool(task.can_start),
                "start_label": self.env._("Start Collection") if task.is_collection else self.env._("Start"),
                "confirm_arrival": bool(task.can_confirm_arrival and task.trip_signed),
                "done": bool(
                    task.is_mine
                    and not task.closed_by_system
                    and not task.is_collection
                    and status in ("assigned", "in_progress")
                ),
                "book_machine": bool(task.can_book_machine or task.can_propose_booking or task.can_book_result_machine),
                "trip_record": bool(task.can_open_trip_record),
                "assign": bool(open_editable),
                "assign_sample": bool(is_testing and open_editable),
                "fail_collection": bool(task.can_fail_collection),
                "cancel": bool(open_editable and not task.closed_by_system and not task.awaits_arrival),
                "edit": bool(task.can_edit and status not in FINAL_STATUSES),
            },
        }

    def _drawer_activities(self, task):
        """Gather chatter comments and audit entries into a single chronological activity stream."""
        items = []
        messages = self.env[MODEL_MAIL_MESSAGE].search(
            [
                ("model", "=", MODEL_TASK),
                ("res_id", "=", task.id),
                ("message_type", "in", ("comment", "notification", "email")),
            ],
            order="date desc, id desc",
            limit=ACTIVITY_LIMIT,
        )
        for msg in messages:
            text = html2plaintext(msg.body or "").strip()
            if not text:
                continue
            author = msg.author_id.name or msg.email_from or self.env._("System")
            items.append(
                {
                    "key": f"msg-{msg.id}",
                    "kind": "comment" if msg.message_type == "comment" else "notice",
                    "date": fields.Datetime.to_string(msg.date),
                    "author": author,
                    "initials": _initials(author),
                    "summary": msg.subject or "",
                    "body": text,
                    "changes": [],
                }
            )

        if self.env.user.has_group(AUDIT_READ_GROUP):
            audit_model = self.env[MODEL_AUDIT_ENTRY]
            action_labels = dict(audit_model._fields["action"]._description_selection(self.env))
            for entry in task.log_ids[:ACTIVITY_LIMIT]:
                author = entry.user_id.name or self.env._("System")
                changes = [change.display_name or "" for change in entry.change_ids if change.display_name]
                items.append(
                    {
                        "key": f"audit-{entry.id}",
                        "kind": "audit",
                        "date": fields.Datetime.to_string(entry.create_date),
                        "author": author,
                        "initials": _initials(author),
                        "summary": action_labels.get(entry.action or "", entry.action or ""),
                        "body": entry.note or "",
                        "changes": changes,
                    }
                )
        else:
            public_fields = {
                "status",
                "assignee_id",
                "assigned_by_id",
                "department_id",
                "claimed_at",
                "reassign_reason",
            }
            audit_model = self.env[MODEL_AUDIT_ENTRY]
            action_labels = dict(audit_model._fields["action"]._description_selection(self.env))
            entries = (
                self.env[MODEL_AUDIT_ENTRY]
                .sudo()
                .search(
                    [("document_model", "=", task._name), ("document_id", "=", task.id)],
                    order="create_date desc, id desc",
                    limit=ACTIVITY_LIMIT,
                )
            )
            for entry in entries:
                changes = [
                    change.display_name
                    for change in entry.change_ids
                    if change.field_name in public_fields and change.display_name
                ]
                if not changes:
                    continue
                author = entry.user_id.name or self.env._("System")
                items.append(
                    {
                        "key": f"audit-{entry.id}",
                        "kind": "audit",
                        "date": fields.Datetime.to_string(entry.create_date),
                        "author": author,
                        "initials": _initials(author),
                        "summary": action_labels.get(entry.action or "", entry.action or ""),
                        "body": entry.note or "",
                        "changes": changes,
                    }
                )
            if task.create_date:
                creator = task.sudo().create_uid.name or self.env._("System")
                items.append(
                    {
                        "key": "milestone-created",
                        "kind": "milestone",
                        "date": fields.Datetime.to_string(task.create_date),
                        "author": creator,
                        "initials": _initials(creator),
                        "summary": self.env._("Created task"),
                        "body": "",
                        "changes": [],
                    }
                )

        items.sort(key=lambda item: str(item["date"] or ""), reverse=True)
        return items[:ACTIVITY_LIMIT]

    @api.model
    def post_drawer_comment(self, task_id: int, body: str):
        """Post a comment on the task's chatter and return the refreshed drawer payload."""
        cleaned = (body or "").strip()
        if not cleaned:
            raise UserError(self.env._("Write a message before posting."))
        task = self.browse(task_id).exists()
        if not task:
            raise UserError(self.env._("This task no longer exists."))
        task.check_access("read")
        task.message_post(body=cleaned, message_type="comment", subtype_xmlid="mail.mt_note")
        return self.get_task_drawer_data(persisted_id(task))

    @api.model
    def update_drawer_task(self, task_id: int, values: dict):
        """Update editable task fields (name, note, deadline, planned_start, planned_end) from the side drawer."""
        task = self.browse(task_id).exists()
        if not task:
            raise UserError(self.env._("This task no longer exists."))
        task.check_access("write")
        if not task.can_edit or task.status in FINAL_STATUSES:
            raise UserError(self.env._("You cannot edit this task."))
        allowed = {"name", "note", "deadline", "planned_start", "planned_end"}
        clean_vals = {key: val for key, val in values.items() if key in allowed}
        if "name" in clean_vals:
            clean_name = str(clean_vals["name"] or "").strip()
            if not clean_name:
                raise UserError(self.env._("Task title cannot be empty."))
            clean_vals["name"] = clean_name
        if clean_vals:
            task.write(clean_vals)
        return self.get_task_drawer_data(persisted_id(task))
