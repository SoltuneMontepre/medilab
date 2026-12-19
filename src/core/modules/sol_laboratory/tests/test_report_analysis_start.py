from datetime import timedelta

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools import format_date

from .report_case import ReportCase
from .scheduling_case import MONDAY

# Friday evening, after the testers' working day: the plan reserves the lead tests from Monday morning.
FRIDAY = MONDAY - timedelta(days=3) + timedelta(hours=10)


@freeze_time(FRIDAY)
@tagged("post_install", "-at_install")
class TestReportAnalysisStart(ReportCase):
    """The lead request's two samples are measured on Friday evening: the first in the booking the plan reserved for it
    on Monday, the second without a booking."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.request.write(
            {
                "sample_ids": [
                    Command.create(
                        {
                            "customer_sample_name": "Lavie bottled water 500 mL",
                            "sample_type_id": cls.sample_type.id,
                            "physical_state": "liquid",
                            "test_ids": [Command.create({"parameter_id": cls.parameter.id})],
                        }
                    )
                ]
            }
        )
        cls.second = cls.request.sample_ids - cls.sample
        cls.second.write({"status": "received", "regulation_id": cls.sample.regulation_id.id})
        cls.testing_task(cls.second.test_ids, cls.tester)

    def test_each_sample_prints_the_day_its_measurement_started_never_a_later_booking(self):
        booking = self.schedule(self.test, self.tester)
        self.second.test_ids.booking_ids._set({"status": "cancelled"})
        unbooked = self.enter(test=self.second.test_ids)
        booked = self.complete()
        self.send(unbooked)
        self.approve(unbooked)

        report = self.report().sudo()
        friday = format_date(report._print_env(), FRIDAY.date())
        self.assertGreater(booking.starts_at.date(), FRIDAY.date())
        self.assertEqual((booked.booking_id, unbooked.booking_id), (booking, booking.browse()))
        self.assertEqual([sample["analysis_started"] for sample in report._binding_samples()], [friday, friday])
