from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import file_open, mute_logger
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import MODEL_SCHEDULED_JOB
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_ORGANISATION,
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SECTOR,
    MODEL_ONBOARDING_SOURCE,
    MODEL_ONBOARDING_STAGED_RECORD,
)
from odoo.addons.sol_onboarding.constants.onboarding import CRAWL_JOB, STAGED_KEPT, STAGED_SUPERSEDED
from odoo.addons.sol_onboarding.services import fetcher
from odoo.addons.sol_onboarding.tests.onboarding_case import OnboardingCase

BOA = "https://www.boa.gov.vn"
ORGANISATION = f"{BOA}/vi/phong-hoa-nghiem-xang-dau"
DECISION = f"{BOA}/sites/default/files/img_import/001l0624-q12WLI8TI0WtpCLg.pdf"
ANNEX = f"{BOA}/sites/default/files/img_import/001-Sfy3iWcRtcTFXUvw.pdf"
# The first page of the test source for food.
FOOD = "https://lab.example/food"
# The laboratory job logs an item that failed its last attempt.
JOB_LOGGER = "odoo.addons.sol_laboratory.models.system.scheduled_job"


def recorded(name):
    with file_open(f"sol_onboarding/tests/pages/boa/{name}", "rb") as page:
        return page.read()


@tagged("post_install", "-at_install")
class TestScopeFile(OnboardingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.boa = cls.env[MODEL_ONBOARDING_SOURCE].sudo().search([("adapter", "=", "boa")], order="id", limit=1)
        # A database that crawled BoA keeps what it staged from the source, which would stop the file staging it.
        cls.env[MODEL_ONBOARDING_STAGED_RECORD].sudo().search(
            [("source_id", "=", cls.boa.id), ("state", "in", STAGED_KEPT)]
        ).state = STAGED_SUPERSEDED

    def run_of(self, name="annex.pdf", **values):
        file = BinaryBytes(recorded(name), filename=name)
        run = self.env[MODEL_ONBOARDING_RUN].with_user(self.admin)
        return run.create({"scope_file": file, "scope_filename": name, **values})

    def collect(self, run):
        run.action_start()
        self.run_until_settled(CRAWL_JOB)
        return run.sudo()

    def listed(self, code):
        """The organisation of the recorded page, listed with this accreditation number; a database that crawled BoA
        lists it already."""
        values = {
            "source_id": self.boa.id,
            "external_key": "phong-hoa-nghiem-xang-dau",
            "name": "Phòng Hóa nghiệm Xăng Dầu",
            "accreditation_code": code,
            "url": ORGANISATION,
            "seen_at": fields.Datetime.now(),
            "active": True,
        }
        organisations = self.env[MODEL_ONBOARDING_ORGANISATION].sudo().with_context(active_test=False)
        listed = organisations.search([("source_id", "=", self.boa.id), ("external_key", "=", values["external_key"])])
        if listed:
            listed.write(values)
            return listed
        return organisations.create(values)

    def test_a_scope_file_stages_its_certificate_fields_and_methods(self):
        run = self.collect(self.run_of())

        certificate = run.staged_record_ids.filtered(lambda record: record.kind == "certificate")
        methods = run.staged_record_ids.filtered(lambda record: record.kind == "testing_method")
        self.assertEqual(run.state, "done")
        self.assertEqual(
            certificate.source_values,
            {"code": "VILAS 001", "issuing_body": "BoA", "valid_from": "", "valid_until": "2029-07-05"},
        )
        self.assertEqual(len(methods), 12)
        self.assertEqual(methods.parent_id, certificate)
        self.assertEqual(
            certificate.page_url, f"/web/content/medilab.onboarding.run/{run.id}/scope_file/annex.pdf?download=true"
        )
        self.assertFalse(run.organisation_id)
        self.assertIn("read the uploaded file annex.pdf", run.log or "")
        self.assertIn("No listed organisation has the accreditation number", run.log or "")

    def test_the_same_scope_file_stages_nothing_again(self):
        self.collect(self.run_of())

        again = self.collect(self.run_of())

        self.assertEqual((again.state, again.staged_count), ("done", 0))

    def test_a_scope_file_adds_nothing_to_what_the_source_publishes(self):
        self.boa.enabled = True
        self.serve(
            {
                ORGANISATION: (200, "text/html; charset=UTF-8", recorded("organisation.html"), {}),
                DECISION: (200, "application/pdf", recorded("decision.pdf"), {}),
                ANNEX: (200, "application/pdf", recorded("annex.pdf"), {}),
            }
        )
        organisation = self.listed("VILAS 001")

        run = self.collect(self.run_of())

        self.assertEqual(run.organisation_id, organisation)
        self.assertEqual(len(run.snapshot_ids), 4)
        kinds = run.staged_record_ids.mapped("kind")
        self.assertEqual((kinds.count("certificate"), kinds.count("testing_method")), (1, 12))
        certificate = run.staged_record_ids.filtered(lambda record: record.kind == "certificate")
        # The file is read first, so the certificate the page gives with the same values stays the file's.
        self.assertEqual(
            certificate.page_url, f"/web/content/{MODEL_ONBOARDING_RUN}/{run.id}/scope_file/annex.pdf?download=true"
        )
        self.assertEqual(certificate.child_ids, run.staged_record_ids.filtered(lambda r: r.kind == "testing_method"))

    def test_file_is_staged_before_the_organisation_pages(self):
        self.boa.enabled = True
        self.serve({ORGANISATION: (503, "text/html", b"", {})})
        run = self.run_of(organisation_id=self.listed("VILAS 001").id)
        run.action_start()

        self.env[MODEL_SCHEDULED_JOB]._by_key(CRAWL_JOB)._run_batch()

        kinds = run.sudo().staged_record_ids.mapped("kind")
        self.assertEqual((kinds.count("certificate"), kinds.count("testing_method")), (1, 12))

    def test_a_file_waits_on_no_unavailable_source(self):
        fetcher.UNAVAILABLE[persisted_id(self.boa)] = fields.Datetime.now() + timedelta(minutes=5)
        run = self.run_of()
        run.action_start()

        self.env[MODEL_SCHEDULED_JOB]._by_key(CRAWL_JOB)._run_batch()

        self.assertEqual(len(run.sudo().staged_record_ids.filtered(lambda record: record.kind == "testing_method")), 12)

    def test_unreachable_source_still_ends_done(self):
        self.boa.enabled = True
        calls = self.serve({ORGANISATION: (503, "text/html", b"", {})})

        run = self.collect(self.run_of(organisation_id=self.listed("VILAS 001").id))

        self.assertEqual(run.state, "done")
        # The first failure is final: the file is read, so the source would only check it.
        self.assertEqual([call.url for call in calls].count(ORGANISATION), 1)
        self.assertEqual(len(run.staged_record_ids.filtered(lambda record: record.kind == "testing_method")), 12)
        self.assertIn(
            f"{ORGANISATION}: the source could not be reached; the scope file was not checked against it.",
            (run.log or "").splitlines(),
        )

    @mute_logger(JOB_LOGGER)
    def test_a_refused_organisation_page_still_fails_the_run(self):
        self.boa.enabled = True

        run = self.collect(self.run_of(organisation_id=self.listed("VILAS 001").id))

        self.assertEqual(run.state, "failed")
        self.assertIn(f"failed {ORGANISATION}: The source answered 404.", (run.log or "").splitlines())

    @mute_logger(JOB_LOGGER)
    def test_an_unreachable_sector_page_still_fails_the_run(self):
        self.env[MODEL_SCHEDULED_JOB]._by_key(CRAWL_JOB).retry_delay_minutes = 0
        self.serve({FOOD: (503, "text/html", b"", {})})
        food = self.env[MODEL_ONBOARDING_SECTOR].search([("code", "=", "food")])

        run = self.collect(self.run_of(sector_ids=food.ids))

        self.assertEqual(run.state, "failed")
        self.assertIn(f"failed {FOOD}: The source answered 503.", (run.log or "").splitlines())

    def test_a_scope_file_of_another_organisation_is_refused(self):
        organisation = self.listed("VILAS 002")
        run = self.run_of(organisation_id=organisation.id)

        with self.assertRaisesRegex(ValidationError, "VILAS 001.*VILAS 002"):
            run.action_start()
        self.assertEqual(run.state, "draft")

    def test_a_file_without_a_list_of_accredited_tests_is_refused(self):
        for name in ("decision.pdf", "organisation.html"):
            with self.subTest(name=name), self.assertRaisesRegex(ValidationError, "list of accredited tests"):
                self.run_of(name).action_start()

    def test_a_scope_file_is_read_while_its_source_is_turned_off(self):
        self.assertFalse(self.boa.enabled)

        run = self.collect(self.run_of())

        self.assertEqual((run.state, run.skipped_count), ("done", 0))
        self.assertTrue(run.staged_record_ids)
