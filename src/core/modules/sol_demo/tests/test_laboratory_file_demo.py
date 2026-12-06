from datetime import datetime
from io import BytesIO
from zipfile import ZipFile

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_laboratory_editing import ONLINE_CONTENT
from odoo.addons.sol_demo.demo_laboratory_files import SAMPLE_RESULT_SAVES, SAVES
from odoo.addons.sol_laboratory.constants.laboratory_files import (
    CONFLICT,
    FILE_READ,
    FILE_WRITE,
    FOLDER_SAMPLE_CLOSED,
    LOCKED,
    RESTORED,
    VERIFIED,
)
from odoo.addons.sol_laboratory.constants.laboratory_uploads import (
    COMPLETED,
    PREPARED,
    REFUSED,
    UNCHANGED,
    UPLOAD_CONFLICT,
    UPLOAD_EXPIRED,
    UPLOAD_FAILED,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_UPLOAD
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestLaboratoryFileDemo(TransactionCase):
    def test_the_completed_samples_result_file_is_readable_but_cannot_add_a_version(self):
        sample = self.env.ref("sol_demo.demo_sample_cabbage_completed")
        file = self.env.ref("sol_demo.demo_laboratory_file_cabbage_results")
        head = self.env.ref("sol_demo.demo_res_users_head_of_department")

        self.assertEqual(sample.status, "completed")
        self.assertEqual(file.folder_id.sample_id, sample)
        file.with_user(head)._check_file_access(FILE_READ)
        with self.assertRaises(LaboratoryFileError) as caught:
            file.with_user(head)._check_file_access(FILE_WRITE)
        self.assertEqual(caught.exception.code, FOLDER_SAMPLE_CLOSED)
        with self.assertRaises(LaboratoryFileError) as caught:
            file.with_user(head)._check_can_add_version(head, None)
        self.assertEqual(caught.exception.code, FOLDER_SAMPLE_CLOSED)

    def test_seed_spreadsheets_contain_xlsx_workbooks(self):
        spreadsheets = [content for key, _, _, content, _ in SAVES if key == "hplc_results"]
        spreadsheets += list(SAMPLE_RESULT_SAVES)
        spreadsheets.append(ONLINE_CONTENT)

        for index, content in enumerate(spreadsheets):
            with self.subTest(index=index):
                assert isinstance(content, bytes), "Seeded spreadsheet is not a byte stream"
                with ZipFile(BytesIO(content)) as workbook:
                    self.assertIn("xl/workbook.xml", workbook.namelist())
                    self.assertIn("xl/worksheets/sheet1.xml", workbook.namelist())

    def test_the_hplc_results_have_five_versions_from_two_computers_one_of_them_restored(self):
        results = self.env.ref("sol_demo.demo_laboratory_file_hplc_results")
        versions = results.version_ids.sorted("number")

        self.assertEqual(versions.mapped("number"), [1, 2, 3, 4, 5])
        self.assertEqual(len(versions.device_id), 2)
        self.assertEqual(versions[3].source, CONFLICT)
        restored = versions[4]
        self.assertEqual((restored.source, restored.restored_from_id), (RESTORED, versions[0]))
        self.assertEqual(results.current_version_id, restored)

    def test_versions_share_stored_content(self):
        results = self.env.ref("sol_demo.demo_laboratory_file_hplc_results").version_ids.sorted("number")
        run = self.env.ref("sol_demo.demo_laboratory_file_aas_run").current_version_id
        copy = self.env.ref("sol_demo.demo_laboratory_file_hplc_run_copy").current_version_id

        self.assertEqual(results[4].content_id, results[0].content_id)
        self.assertEqual(copy.content_id, run.content_id)
        self.assertNotEqual(copy.file_id.folder_id, run.file_id.folder_id)
        self.assertEqual(run.content_id.sudo().state, VERIFIED)

    def test_seeding_again_adds_nothing(self):
        from odoo.addons.sol_demo.demo_laboratory_files import seed_laboratory_file_restores

        results = self.env.ref("sol_demo.demo_laboratory_file_hplc_results")

        seed_laboratory_file_restores(self.env)

        self.assertEqual(len(results.version_ids), 5)

    def test_every_editing_session_of_the_lead_results_was_opened_before_its_last_activity(self):
        sessions = (
            self.env.ref("sol_demo.demo_laboratory_editing_session_lead_results_saved")
            | self.env.ref("sol_demo.demo_laboratory_editing_session_lead_results_expired")
            | self.env.ref("sol_demo.demo_laboratory_editing_session_lead_results_open")
        )
        for session in sessions:
            with self.subTest(session=session.id):
                opened = assert_instance(session.create_date, datetime)
                self.assertLessEqual(opened, assert_instance(session.last_activity_at, datetime))

    def test_the_uploads_of_the_testers_computers_are_in_each_state_a_computer_reads(self):
        uploads = self.env[MODEL_LABORATORY_UPLOAD].sudo().search([("idempotency_key", "=like", "demo-%")])

        statuses = [COMPLETED, UPLOAD_CONFLICT, UNCHANGED, REFUSED, UPLOAD_FAILED, PREPARED, UPLOAD_EXPIRED]
        self.assertEqual(sorted(uploads.mapped("status")), sorted(statuses))
        refused = uploads.filtered(lambda upload: upload.status == REFUSED)
        self.assertEqual((refused.failure_code, refused.content_id.state), (LOCKED, VERIFIED))
