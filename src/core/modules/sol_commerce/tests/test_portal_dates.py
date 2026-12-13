from datetime import date, datetime

from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tools import format_date, format_datetime

from .portal_case import PortalCase


@tagged("post_install", "-at_install")
class TestPortalDates(PortalCase):
    """Portal dates follow the customer's language's date format, and times show hours and minutes."""

    def test_the_order_page_shows_times_to_the_minute(self):
        submitted = datetime(2026, 11, 30, 11, 14, 1)
        order = self.make_order([(self.lead_product, 1)], status="submitted", submitted_at=submitted)
        env = self.env(user=self.portal, context={"lang": self.portal.lang})

        text = self.page(f"/orders/{order.id}")

        self.assertIn(format_datetime(env, submitted, dt_format="short"), text)
        self.assertNotIn(format_datetime(env, submitted), text)

    def test_the_preferred_days_keep_the_language_order_of_day_and_month(self):
        self.make_order([(self.lead_product, 1)])
        env = self.env(context={"lang": self.portal.lang})
        tree = self.tree("/cart/details")

        days = self.texts(tree, "//input[@name='collection_date'][@value!='']/@value")
        labels = self.texts(tree, "//label[contains(@class, 'o_medilab_day_chip')]/span[2]/text()")

        self.assertTrue(days)
        self.assertEqual(labels, [format_date(env, date.fromisoformat(day), date_format="MM/dd") for day in days])

    # The page counts days in the customer's timezone and the test in the server's: run at an hour both share the day.
    @freeze_time("2026-12-07 02:00:00")
    def test_the_checkout_omits_days_too_late_for_results(self):
        order = self.make_order([(self.lead_product, 1)])
        # The days start tomorrow in the customer's time zone, as the page counts them.
        collection_days = order.with_context(tz=self.portal.tz or "UTC")._collection_days()
        order.write({"requested_date": collection_days[3], "expected_collection_date": collection_days[4]})

        tree = self.tree("/cart/details")
        days = self.texts(tree, "//input[@name='collection_date'][@value!='']/@value")
        checked = self.texts(tree, "//input[@name='collection_date'][@checked]/@value")

        self.assertEqual(days, [day.isoformat() for day in collection_days[:3]])
        self.assertEqual(checked, [""])
        self.assertEqual(order.expected_collection_date, collection_days[4])

        path = "/cart/details/save"
        bad_day = self.post(path, "/cart/details", collection_date=collection_days[5].isoformat())
        self.assertEqual(bad_day.status_code, 204)
        order.invalidate_recordset(["expected_collection_date"])
        self.assertEqual(order.expected_collection_date, collection_days[4])

        flexible = self.post(path, "/cart/details", collection_date="")
        self.assertEqual(flexible.status_code, 204)
        order.invalidate_recordset(["expected_collection_date"])
        self.assertFalse(order.expected_collection_date)
