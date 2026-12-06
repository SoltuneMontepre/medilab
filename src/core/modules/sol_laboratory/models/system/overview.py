import ast
from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.approvals import STATE_REJECTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ACTIONS_ACT_WINDOW,
    MODEL_OVERVIEW,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.xml_ids import (
    SAMPLE_ACTION,
    SAMPLE_HANDOVER_ACTION,
    SAMPLE_TEST_ACTION,
    TEST_REQUEST_ACTION,
    TEST_RESULT_ACTION,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_overview as OverviewBase
else:
    OverviewBase = object

# How many days after today still count as due soon.
SOON_DAYS = 3
SEARCH_DEFAULT_PREFIX = "search_default_"

TONE_DANGER = "danger"
TONE_INFO = "info"
TONE_MUTED = "muted"
TONE_SUCCESS = "success"
TONE_WARNING = "warning"

# Where a count shows: a document's total, a segment of its status bar, a figure beside its total, or a deadline
# totalled across documents.
GROUP_TOTAL = "total"
GROUP_STATUS = "status"
GROUP_EXTRA = "extra"
GROUP_DEADLINE = "deadline"
OVERDUE = "overdue"
DUE_TODAY = "due_today"
DUE_SOON = "due_soon"
# The deadlines in the order shown, with their tone and icon.
DEADLINES = (
    (OVERDUE, TONE_DANGER, "warning"),
    (DUE_TODAY, TONE_WARNING, "today"),
    (DUE_SOON, TONE_MUTED, "schedule"),
)

REQUEST_TONES = {
    "confirmed": TONE_INFO,
    "sample_received": TONE_INFO,
    "testing": TONE_INFO,
    "awaiting_approval": TONE_WARNING,
    "completed": TONE_SUCCESS,
    "reported": TONE_SUCCESS,
    "delivered": TONE_SUCCESS,
    "cancelled": TONE_DANGER,
}
REQUEST_OPEN_STATUSES = ("confirmed", "sample_received", "testing", "awaiting_approval")
SAMPLE_TONES = {
    "expected": TONE_WARNING,
    "collecting": TONE_INFO,
    "received": TONE_INFO,
    "in_department": TONE_INFO,
    "on_hold": TONE_WARNING,
    "rejected": TONE_DANGER,
    "testing": TONE_INFO,
    "awaiting_approval": TONE_WARNING,
    "completed": TONE_SUCCESS,
    "reported": TONE_SUCCESS,
    "retained": TONE_SUCCESS,
    "disposed": TONE_SUCCESS,
    "returned": TONE_SUCCESS,
    "cancelled": TONE_DANGER,
}
SAMPLE_TEST_TONES = {
    "waiting": TONE_WARNING,
    "assigned": TONE_INFO,
    "testing": TONE_INFO,
    "outsourced": TONE_INFO,
    "result_entered": TONE_WARNING,
    "approved": TONE_SUCCESS,
    "cancelled": TONE_DANGER,
}
SAMPLE_TEST_FINAL_STATUSES = ("approved", "cancelled")
REQUEST_ICON = "assignment"
SAMPLE_ICON = "science"
SAMPLE_TEST_ICON = "tune"
HANDOVER_ICON = "local_shipping"


# Bảng Thông Tin
class Overview(models.AbstractModel, OverviewBase):
    _name = MODEL_OVERVIEW
    _description = "Overview"

    @api.model
    def get_overview_data(self):
        """What the current person can read: the work due across documents, then each document by status."""
        sections = []
        for section in self._overview_sections():
            groups = {GROUP_TOTAL: [], GROUP_STATUS: [], GROUP_EXTRA: [], GROUP_DEADLINE: []}
            for tile in section["tiles"]:
                action = self._tile_window(tile)
                if action:
                    count = self.env[action.res_model].search_count(self._tile_domain(action, tile))
                    shown = {key: tile[key] for key in ("key", "label", "tone")}
                    groups[tile["group"]].append({**shown, "count": count})
            if any(groups.values()):
                sections.append(
                    {
                        "key": section["key"],
                        "label": section["label"],
                        "icon": section["icon"],
                        "total": next(iter(groups[GROUP_TOTAL]), None),
                        "statuses": groups[GROUP_STATUS],
                        "extras": groups[GROUP_EXTRA],
                        "deadlines": groups[GROUP_DEADLINE],
                    }
                )
        deadlines = self._deadline_totals(sections)
        for section in sections:
            del section["deadlines"]
        return {"deadlines": deadlines, "sections": sections}

    @api.model
    def get_tile_action(self, section_key, tile_key):
        """The list a count opens: the document's own list, holding the records counted."""
        section = next(section for section in self._overview_sections() if section["key"] == section_key)
        tile = next(tile for tile in section["tiles"] if tile["key"] == tile_key)
        action = self._tile_window(tile)
        if not action:
            raise AccessError(self.env._("You are not allowed to open this screen."))
        values = self.env[MODEL_IR_ACTIONS_ACT_WINDOW]._for_xml_id(tile["action"])
        # The list's own default filters would hide records the count includes.
        context = {
            key: value
            for key, value in ast.literal_eval((values.get("context") or "{}").strip()).items()
            if not key.startswith(SEARCH_DEFAULT_PREFIX)
        }
        name = f"{section['label']}: {tile['label']}"
        values.update(
            name=name,
            display_name=name,
            domain=list(self._tile_domain(action, tile)),
            context=context,
        )
        return values

    @api.model
    def _deadline_totals(self, sections):
        """Each deadline totalled across the sections that count it, with the count of each section."""
        labels = self._deadline_labels()
        totals = []
        for key, tone, icon in DEADLINES:
            parts = [
                {"section": section["key"], "label": section["label"], "count": tile["count"]}
                for section in sections
                for tile in section["deadlines"]
                if tile["key"] == key
            ]
            if parts:
                totals.append(
                    {
                        "key": key,
                        "label": labels[key],
                        "tone": tone,
                        "icon": icon,
                        "count": sum(part["count"] for part in parts),
                        "parts": [part for part in parts if part["count"]],
                    }
                )
        return totals

    @api.model
    def _deadline_labels(self):
        return {
            OVERDUE: self.env._("Overdue"),
            DUE_TODAY: self.env._("Due today"),
            DUE_SOON: self.env._("Due in the next 3 days"),
        }

    @api.model
    def _tile_window(self, tile):
        """The window action of a count, or nothing when the person may not open it or read its document."""
        # Only administrators read window actions; the check below still counts the person's own groups.
        action = self.env.ref(tile["action"]).sudo()
        try:
            action._check_group_access()
        except AccessError:
            return None
        return action if self.env[action.res_model].has_access("read") else None

    @api.model
    def _tile_domain(self, action, tile):
        return Domain(ast.literal_eval((action.domain or "[]").strip())) & tile["domain"]

    @api.model
    def _overview_sections(self):
        """Every section with its counts; a module adds the sections of its documents."""
        return [
            self._test_request_section(),
            self._sample_section(),
            self._sample_test_section(),
            self._handover_section(),
        ]

    @api.model
    def _test_request_section(self):
        tiles = [self._total_tile(TEST_REQUEST_ACTION, [("status", "!=", "draft")])]
        tiles += self._status_tiles(MODEL_TEST_REQUEST, "status", REQUEST_TONES, TEST_REQUEST_ACTION)
        tiles += self._deadline_tiles(
            "committed_date", TEST_REQUEST_ACTION, [("status", "in", REQUEST_OPEN_STATUSES)], timed=False
        )
        return self._section("test_requests", TEST_REQUEST_ACTION, tiles, REQUEST_ICON)

    @api.model
    def _sample_section(self):
        tiles = [self._total_tile(SAMPLE_ACTION, [])]
        tiles += self._status_tiles(MODEL_SAMPLE, "status", SAMPLE_TONES, SAMPLE_ACTION)
        return self._section("samples", SAMPLE_ACTION, tiles, SAMPLE_ICON)

    @api.model
    def _sample_test_section(self):
        tiles = [self._total_tile(SAMPLE_TEST_ACTION, [])]
        tiles += self._status_tiles(MODEL_SAMPLE_TEST, "status", SAMPLE_TEST_TONES, SAMPLE_TEST_ACTION)
        tiles.append(
            self._tile(
                "rejected_results",
                self.env._("Rejected results"),
                TONE_DANGER,
                TEST_RESULT_ACTION,
                [("status", "=", STATE_REJECTED)],
                group=GROUP_EXTRA,
            )
        )
        tiles += self._deadline_tiles(
            "due_date", SAMPLE_TEST_ACTION, [("status", "not in", SAMPLE_TEST_FINAL_STATUSES)], timed=True
        )
        return self._section("sample_tests", SAMPLE_TEST_ACTION, tiles, SAMPLE_TEST_ICON)

    @api.model
    def _handover_section(self):
        tiles = [
            self._tile(
                "expected", self.env._("Samples expected"), TONE_WARNING, SAMPLE_ACTION, [("status", "=", "expected")]
            ),
            self._tile(
                "central_store",
                self.env._("In the central store"),
                TONE_INFO,
                SAMPLE_ACTION,
                [("status", "=", "received")],
            ),
            self._tile(
                "on_the_way",
                self.env._("On the way to a department"),
                TONE_INFO,
                SAMPLE_HANDOVER_ACTION,
                [("status", "=", "delivering")],
            ),
            self._tile(
                "received",
                self.env._("Received by a department"),
                TONE_SUCCESS,
                SAMPLE_HANDOVER_ACTION,
                [("status", "=", "received")],
            ),
        ]
        return self._section("handovers", SAMPLE_HANDOVER_ACTION, tiles, HANDOVER_ICON)

    @api.model
    def _section(self, key, action, tiles, icon):
        """A section named after the list of its document."""
        return {"key": key, "label": self.env.ref(action).sudo().name, "icon": icon, "tiles": tiles}

    @api.model
    def _tile(self, key, label, tone, action, domain, group=GROUP_STATUS):
        return {"key": key, "label": label, "tone": tone, "group": group, "action": action, "domain": Domain(domain)}

    @api.model
    def _total_tile(self, action, domain):
        return self._tile("total", self.env._("Total"), TONE_MUTED, action, domain, group=GROUP_TOTAL)

    @api.model
    def _status_tiles(self, model, field, tones, action, domain=()):
        """One count per status in `tones`, labelled as the status is on the document."""
        labels = dict(self.env[model]._fields[field]._description_selection(self.env))
        return [
            self._tile(status, labels[status], tone, action, Domain(domain) & Domain(field, "=", status))
            for status, tone in tones.items()
        ]

    @api.model
    def _deadline_tiles(self, field, action, open_domain, timed):
        """Overdue, due today and due soon among the open records, by the person's own day."""
        day_start, day_end = self.env[MODEL_TASK]._today_bounds()
        if timed:
            start = fields.Datetime.to_string(day_start)
            end = fields.Datetime.to_string(day_end)
            soon_end = fields.Datetime.to_string(day_end + timedelta(days=SOON_DAYS))
        else:
            today = fields.Date.context_today(self.with_context(tz=self.env.user.tz or self.env.company.tz or "UTC"))
            start = fields.Date.to_string(today)
            end = fields.Date.to_string(today + timedelta(days=1))
            soon_end = fields.Date.to_string(today + timedelta(days=SOON_DAYS + 1))
        is_open = Domain(open_domain)
        periods = {
            OVERDUE: Domain(field, "<", start),
            DUE_TODAY: Domain(field, ">=", start) & Domain(field, "<", end),
            DUE_SOON: Domain(field, ">=", end) & Domain(field, "<", soon_end),
        }
        labels = self._deadline_labels()
        return [
            self._tile(key, labels[key], tone, action, is_open & periods[key], group=GROUP_DEADLINE)
            for key, tone, _icon in DEADLINES
        ]
