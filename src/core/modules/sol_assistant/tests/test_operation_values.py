from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.commerce import MODEL_ORDER
from odoo.addons.sol_assistant.operations import order_templates
from odoo.addons.sol_assistant.operations.accreditation_changes import import_row
from odoo.addons.sol_assistant.operations.order_reports import order_of_number, orders_reports_to_deliver
from odoo.addons.sol_assistant.operations.orders import offered_ways
from odoo.addons.sol_assistant.operations.readiness import way_pairs
from odoo.addons.sol_assistant.services.operations import OperationRefused, coerced


class Sortable(list):
    """Records that sort as a recordset does, by a key."""

    def sorted(self, key):
        return Sortable(sorted(self, key=key))


@tagged("post_install", "-at_install")
class OperationValuesTest(TransactionCase):
    """The values the operations read from the rows, ways and templates they are given."""

    def test_a_row_to_import_is_refused_before_anything_is_imported(self):
        for given, refusal in (
            ("A1", "is not a scope line"),
            ({"code": " "}, "has no code"),
            ({"code": "A1", "name": 5}, "must be a text"),
            ({"code": "A1", "name": "Lead"}, "at least one parameter and one sample type"),
        ):
            with self.subTest(given=given), self.assertRaisesRegex(OperationRefused, refusal):
                import_row(self.env, 1, given)

    def test_an_argument_is_taken_as_the_type_its_schema_wants_where_one_reading_is_possible(self):
        numbers = {"type": "array", "items": {"type": "integer"}}
        for expected, given, taken in (
            ({"type": "integer"}, " 4 ", 4),
            ({"type": "integer"}, "four", "four"),
            ({"type": "boolean"}, "True", True),
            ({"type": "boolean"}, "yes", "yes"),
            ({"type": "string"}, 4, "4"),
            ({"type": "string"}, False, False),
            (numbers, "7", [7]),
            (numbers, ["7", 8], [7, 8]),
            (numbers, None, None),
        ):
            with self.subTest(expected=expected, given=given):
                self.assertEqual(coerced(expected, given), taken)

    def test_an_orders_report_delivery_is_read_by_the_orders_number(self):
        if MODEL_ORDER not in self.env:
            self.skipTest("Orders come with the commerce module.")
        partner = self.env["res.partner"].create({"name": "Lake Co"})
        order = self.env[MODEL_ORDER].create({"partner_id": partner.id})
        number = str(order.name)

        answer = orders_reports_to_deliver(self.env, {"order": f" {number.lower()} "})

        self.assertEqual(order_of_number(self.env, number), order)
        self.assertEqual((answer["count"], answer["orders"][0]["order"]), (1, number))
        self.assertEqual(orders_reports_to_deliver(self.env, {"order_id": order.id})["orders"], answer["orders"])
        self.assertNotIn(order.id, [row["id"] for row in orders_reports_to_deliver(self.env, {})["orders"]])
        with self.assertRaisesRegex(OperationRefused, "No order S-none was found"):
            orders_reports_to_deliver(self.env, {"order": "S-none"})

    def test_a_way_is_checked_on_the_sample_types_it_is_asked_about_or_applies_to(self):
        applied = SimpleNamespace(applicability_ids=SimpleNamespace(sample_type_id=["water", "soil"]))
        bare = SimpleNamespace(applicability_ids=SimpleNamespace(sample_type_id=[]))
        self.assertEqual(way_pairs([applied], "air", None), [(applied, "air")])
        self.assertEqual(way_pairs([applied, bare], None, None), [(applied, "water"), (applied, "soil"), (bare, None)])
        self.assertEqual(way_pairs([applied], None, ["food"]), [(applied, "food")])

    def test_the_default_way_of_testing_is_offered_first(self):
        parameter = SimpleNamespace(
            _default_way=lambda _sample_type: "by ICP",
            _offered_ways=lambda _sample_type, _partner: Sortable(["by AAS", "by ICP", "by UV"]),
        )
        self.assertEqual(offered_ways(parameter, "water", None), ["by ICP", "by AAS", "by UV"])

    def test_a_template_order_adds_what_can_be_ordered_and_warns_of_the_rest(self):
        if MODEL_ORDER not in self.env:
            self.skipTest("Orders come with the commerce module.")

        def selection(name, reason):
            return SimpleNamespace(product_id=SimpleNamespace(display_name=name), quantity=1, reason=reason)

        items = [selection("Lead", ""), selection("Arsenic", "It is no longer on sale.")]
        for item in items:
            item._unavailability_reason = lambda item=item: item.reason
        template = SimpleNamespace(name="Monthly water", customer_id=SimpleNamespace(name="Lake Co"), line_ids=items)
        with (
            patch.object(order_templates, "template_of", return_value=template),
            patch.object(order_templates, "may_use", return_value=None),
        ):
            summary = order_templates.from_template_summary(self.env, {})
        self.assertEqual([line["label"] for line in summary["lines"]], ["Lead"])
        self.assertEqual(len(summary["warnings"]), 1)
        self.assertIn("Arsenic", summary["warnings"][0]["text"])
