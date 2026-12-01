from odoo.fields import Domain
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_OVERVIEW
from odoo.addons.sol_laboratory.constants.notifications import VIETNAM_ZONE
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REQUEST_ACTION


@tagged("post_install", "-at_install")
class TestOverviewDeadlines(TransactionCase):
    def test_a_person_without_a_time_zone_counts_the_days_of_the_company(self):
        # 17:30 UTC on 1 December is already 2 December in Vietnam.
        self.env.company.tz = VIETNAM_ZONE
        user = new_test_user(self.env, login="overview.reader", groups="base.group_user")
        user.tz = False
        overview = self.env[MODEL_OVERVIEW].with_user(user)

        with self.mock_datetime_and_now("2026-12-01 17:30:00"):
            tiles = overview._deadline_tiles("committed_date", TEST_REQUEST_ACTION, [], timed=False)

        due_today = next(tile for tile in tiles if tile["key"] == "due_today")
        expected = Domain("committed_date", ">=", "2026-12-02") & Domain("committed_date", "<", "2026-12-03")
        self.assertEqual(due_today["domain"], expected)
