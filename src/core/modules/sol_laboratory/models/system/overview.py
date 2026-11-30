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
# The icon a tile takes from its tone when it names none.
TONE_ICONS = {
    TONE_DANGER: "cancel",
    TONE_INFO: "autorenew",
    TONE_MUTED: "edit",
    TONE_SUCCESS: "check_circle",
    TONE_WARNING: "hourglass_empty",
}
GROUP_STATUS = "status"
GROUP_DEADLINE = "deadline"

REQUEST_TONES = {
    "confirmed": TONE_INFO,
    "sample_received": TONE_INFO,
    "testing": TONE_INFO,
    "awaiting_approval": TONE_WARNING,
    "completed": TONE_SUCCESS,
    "reported": TONE_SUCCESS,
    "cancelled": TONE_DANGER,
}
REQUEST_OPEN_STATUSES = ("confirmed", "sample_received", "testing", "awaiting_approval")
SAMPLE_TONES = {
    "expected": TONE_WARNING,
    "received": TONE_INFO,
    "on_hold": TONE_WARNING,
    "rejected": TONE_DANGER,
    "testing": TONE_INFO,
    "awaiting_approval": TONE_WARNING,
    "completed": TONE_SUCCESS,
    "reported": TONE_SUCCESS,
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
        """The sections the current person can read, each with the count of every tile."""
        sections = []
        for section in self._overview_sections():
            groups = {GROUP_STATUS: [], GROUP_DEADLINE: []}
            for tile in section["tiles"]:
                action = self._tile_window(tile)
                if action:
                    count = self.env[action.res_model].search_count(self._tile_domain(action, tile))
                    shown = {key: tile[key] for key in ("key", "label", "tone", "icon")}
                    groups[tile["group"]].append({**shown, "count": count})
            rows = [tiles for tiles in groups.values() if tiles]
            if rows:
                shown = {key: section[key] for key in ("key", "label", "icon")}
                sections.append({**shown, "rows": rows})
        return sections

    @api.model
    def get_tile_action(self, section_key, tile_key):
        """The list a tile opens: the document's own list, holding the records the tile counts."""
        section = next(section for section in self._overview_sections() if section["key"] == section_key)
        tile = next(tile for tile in section["tiles"] if tile["key"] == tile_key)
        action = self._tile_window(tile)
        if not action:
            raise AccessError(self.env._("You are not allowed to open this screen."))
        values = self.env[MODEL_IR_ACTIONS_ACT_WINDOW]._for_xml_id(tile["action"])
        # The list's own default filters would hide records the tile counts.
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
    def _tile_window(self, tile):
        """The window action of a tile, or nothing when the person may not open it or read its document."""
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
        """Every section with its tiles; a module adds the sections of its documents."""
        return [
            self._test_request_section(),
            self._sample_section(),
            self._sample_test_section(),
            self._handover_section(),
        ]

    @api.model
    def _test_request_section(self):
        tiles = [
            self._tile(
                "total",
                self.env._("Total"),
                TONE_MUTED,
                TEST_REQUEST_ACTION,
                [("status", "!=", "draft")],
                icon=REQUEST_ICON,
            )
        ]
        tiles += self._status_tiles(MODEL_TEST_REQUEST, "status", REQUEST_TONES, TEST_REQUEST_ACTION)
        tiles += self._deadline_tiles(
            "committed_date", TEST_REQUEST_ACTION, [("status", "in", REQUEST_OPEN_STATUSES)], timed=False
        )
        return self._section("test_requests", TEST_REQUEST_ACTION, tiles, REQUEST_ICON)

    @api.model
    def _sample_section(self):
        tiles = [self._tile("total", self.env._("Total"), TONE_MUTED, SAMPLE_ACTION, [], icon=SAMPLE_ICON)]
        tiles += self._status_tiles(MODEL_SAMPLE, "status", SAMPLE_TONES, SAMPLE_ACTION)
        return self._section("samples", SAMPLE_ACTION, tiles, SAMPLE_ICON)

    @api.model
    def _sample_test_section(self):
        tiles = [self._tile("total", self.env._("Total"), TONE_MUTED, SAMPLE_TEST_ACTION, [], icon=SAMPLE_TEST_ICON)]
        tiles += self._status_tiles(MODEL_SAMPLE_TEST, "status", SAMPLE_TEST_TONES, SAMPLE_TEST_ACTION)
        tiles.append(
            self._tile(
                "rejected_results",
                self.env._("Rejected results"),
                TONE_DANGER,
                TEST_RESULT_ACTION,
                [("status", "=", STATE_REJECTED)],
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
                "on_the_way",
                self.env._("On the way to a department"),
                TONE_INFO,
                SAMPLE_HANDOVER_ACTION,
                [("received_at", "=", False)],
                icon=HANDOVER_ICON,
            ),
            self._tile(
                "received",
                self.env._("Received by a department"),
                TONE_SUCCESS,
                SAMPLE_HANDOVER_ACTION,
                [("received_at", "!=", False)],
            ),
        ]
        return self._section("handovers", SAMPLE_HANDOVER_ACTION, tiles, HANDOVER_ICON)

    @api.model
    def _section(self, key, action, tiles, icon):
        """A section named after the list of its document."""
        return {"key": key, "label": self.env.ref(action).sudo().name, "icon": icon, "tiles": tiles}

    @api.model
    def _tile(self, key, label, tone, action, domain, icon=None, group=GROUP_STATUS):
        return {
            "key": key,
            "label": label,
            "tone": tone,
            "icon": icon or TONE_ICONS[tone],
            "group": group,
            "action": action,
            "domain": Domain(domain),
        }

    @api.model
    def _status_tiles(self, model, field, tones, action, domain=()):
        """One tile per status in `tones`, labelled as the status is on the document."""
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
            today = fields.Date.context_today(self.with_context(tz=self.env.user.tz or "UTC"))
            start = fields.Date.to_string(today)
            end = fields.Date.to_string(today + timedelta(days=1))
            soon_end = fields.Date.to_string(today + timedelta(days=SOON_DAYS + 1))
        is_open = Domain(open_domain)
        today = Domain(field, ">=", start) & Domain(field, "<", end)
        soon = Domain(field, ">=", end) & Domain(field, "<", soon_end)
        periods = (
            ("overdue", self.env._("Overdue"), TONE_DANGER, "warning", Domain(field, "<", start)),
            ("due_today", self.env._("Due today"), TONE_WARNING, "today", today),
            ("due_soon", self.env._("Due in the next 3 days"), TONE_INFO, "schedule", soon),
        )
        return [
            self._tile(key, label, tone, action, is_open & period, icon=icon, group=GROUP_DEADLINE)
            for key, label, tone, icon, period in periods
        ]
