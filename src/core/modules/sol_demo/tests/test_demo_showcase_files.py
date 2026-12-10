import posixpath

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_dispatches import REPORT_NAME
from odoo.addons.sol_demo.demo_draft_result_files import DRAFT_RESULT_FILES
from odoo.addons.sol_demo.demo_outsourcing_showcase import DRAFT_RESULT
from odoo.addons.sol_demo.demo_subcontractor_upload import RECEIVED_DISPATCH
from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.laboratory_files import RESULT, UPLOADED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_FILE,
    MODEL_RES_USERS,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# Small enough to keep in the demo: a few kilobytes each.
MAX_SIZE = 20_000


@tagged("post_install", "-at_install")
class TestDemoShowcaseFiles(TransactionCase):
    """The files of the draft lead result of the outsourcing request, and the report Phương Bắc's person uploaded on the
    portal. Both are seeded only when the laboratory files bucket answers."""

    def user(self, person):
        return reference_as(self.env[MODEL_RES_USERS], f"sol_demo.demo_res_users_{person}")

    def seeded_file(self, name):
        file = reference_as(self.env[MODEL_LABORATORY_FILE], f"sol_demo.{name}", raise_if_not_found=False)
        if not file:
            self.skipTest("The demo files need the laboratory files bucket.")
        return file

    def drive_paths(self, person, sample):
        drive = self.env[MODEL_TEST_RESULT].with_user(self.user(person)).sample_drive(sample.id)
        return {row["path"] for row in drive["files"]}

    def test_the_draft_result_links_a_pdf_an_image_and_a_csv_of_its_result_folder(self):
        self.seeded_file("demo_laboratory_file_outsourcing_draft_pdf")
        result = reference_as(self.env[MODEL_TEST_RESULT], DRAFT_RESULT)
        tester = self.user("tester")
        versions = result.sudo().file_version_ids

        self.assertEqual(result.status, STATE_NONE)
        self.assertEqual(
            sorted(posixpath.splitext(file.path or "")[1].lstrip(".") for file in versions.file_id),
            sorted(DRAFT_RESULT_FILES),
        )
        for version in versions:
            with self.subTest(path=version.file_id.path):
                self.assertEqual(version.folder_id.sample_id, result.sample_id)
                self.assertEqual(version.folder_id.category, RESULT)
                self.assertEqual((version.source, version.user_id), (UPLOADED, tester))
                self.assertLess(0, version.size)
                self.assertLess(version.size, MAX_SIZE)
        self.assertLessEqual(set(versions.file_id.mapped("path")), self.drive_paths("tester", result.sample_id))

    def test_the_subcontractors_report_is_on_the_dispatch_page_and_in_the_heads_result_folder(self):
        file = self.seeded_file("demo_laboratory_file_subcontractor_report")
        dispatch = reference_as(self.env[MODEL_SUBCONTRACT_DISPATCH], RECEIVED_DISPATCH)
        subcontractor = self.user("subcontractor")
        portal = dispatch.with_user(subcontractor)._portal_dispatches(subcontractor, dispatch.id)

        listed = [version for versions in portal._portal_files().values() for version in versions]

        self.assertEqual(listed, [file.current_version_id])
        self.assertEqual(file.current_version_id.user_id, subcontractor)
        self.assertEqual(file.path, f"{dispatch.subcontractor_id.code}/{REPORT_NAME}")
        self.assertEqual(file.folder_id.category, RESULT)
        self.assertLess(file.current_version_id.size, MAX_SIZE)
        self.assertIn(file.path, self.drive_paths("head_of_department", file.folder_id.sample_id))
