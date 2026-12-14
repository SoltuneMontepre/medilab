from odoo.tests import tagged

from .json_rpc_case import JsonRpcCase
from .laboratory_signing_case import MEMBER_PERMISSIONS, LaboratorySigningCase
from .signing_ready import signing_code
from odoo.addons.sol_laboratory.constants.approvals import DECISION_SIGNED, STATE_APPROVED, STATE_NONE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_LABORATORY_FOLDER,
    MODEL_SAMPLE,
    MODEL_SIGNING_CONFIRMATION,
)

USER_ERROR = "odoo.exceptions.UserError"
ACCESS_ERROR = "odoo.exceptions.AccessError"
LABORATORY_FILE_ERROR = "odoo.addons.sol_laboratory.services.laboratory_file_error.LaboratoryFileError"
NOT_CURRENT = "Only the current version of a file is signed; this one has a newer version."
NEVER_CHANGES = "A version's number, content and origin never change; save the file again instead."


@tagged("post_install", "-at_install")
class TestApiWf04Files(JsonRpcCase, LaboratorySigningCase):
    """WF-04 API cases: laboratory folders, file versions and their signing called over HTTP as each role."""

    def test_the_head_signs_the_current_version_of_a_result_file_with_a_signing_code(self):
        version = self.result_version()
        self.sign_in(self.head.user_id)

        step = self.call(MODEL_LABORATORY_FILE_VERSION, "action_request_sign", [[version.id]])
        self.assertEqual((step["res_model"], version.approval_state), (MODEL_SIGNING_CONFIRMATION, STATE_NONE))
        self.call(MODEL_SIGNING_CONFIRMATION, "write", [[step["res_id"]], {"code": signing_code()}])
        self.call(MODEL_SIGNING_CONFIRMATION, "action_confirm", [[step["res_id"]]])

        signature = self.signatures(version)
        self.assertEqual(
            (signature.signer_id, signature.decision, signature.document_hash),
            (self.head, DECISION_SIGNED, version.sha256),
        )
        self.assertEqual(version.approval_state, STATE_APPROVED)
        self.assertEqual(version.file_id.current_approval_state, STATE_APPROVED)

    def test_a_version_that_is_not_the_current_one_of_its_file_cannot_be_signed(self):
        first = self.result_version()
        current = self.result_version("lead 0.005 mg/L")
        conflict = self.result_version("lead 0.006 mg/L", base_version=first)
        self.sign_in(self.head.user_id)

        for version in (first, conflict):
            with self.subTest(number=version.number, source=version.source):
                refusal = self.refusal(MODEL_LABORATORY_FILE_VERSION, "action_request_sign", [[version.id]])

                self.assertEqual(refusal, (USER_ERROR, NOT_CURRENT))
                self.assertEqual(version.approval_state, STATE_NONE)
                self.assertFalse(self.signatures(version))
        self.assertEqual((first.file_id.current_version_id, current.approval_state), (current, STATE_NONE))

    def test_rejecting_a_file_version_without_a_reason_is_refused(self):
        version = self.result_version()
        self.sign_in(self.head.user_id)

        for reason in ("", "   "):
            with self.subTest(reason=reason):
                refusal = self.refusal(MODEL_LABORATORY_FILE_VERSION, "action_reject", [[version.id], reason])

                self.assertEqual(refusal, (USER_ERROR, "A rejection needs a reason."))
        self.assertEqual(version.approval_state, STATE_NONE)
        self.assertFalse(self.signatures(version))

    def test_a_person_of_another_department_cannot_create_the_folders_of_a_sample(self):
        sample = self.create_request().sample_ids
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        outsider = self.create_person("Vo Thi Hoa", microbiology, "hoa.vo", permissions=MEMBER_PERMISSIONS)
        self.sign_in(outsider.user_id)

        refusal = self.refusal(MODEL_SAMPLE, "action_create_laboratory_folders", [[sample.id]])

        self.assertEqual(
            refusal,
            (
                LABORATORY_FILE_ERROR,
                f"Only the Lab Head and the people of a department that tests {sample.code} create its folders.",
            ),
        )
        self.assertFalse(self.env[MODEL_LABORATORY_FOLDER].search([("sample_id", "=", sample.id)]))

    def test_no_one_changes_the_hash_or_the_size_of_a_file_version_or_deletes_it(self):
        version = self.result_version()
        kept = (version.sha256, version.size)

        for user in (self.administrator, self.saver.user_id):
            self.sign_in(user)
            for values in ({"sha256": "0" * 64}, {"size": 1}):
                with self.subTest(user=user.login, values=values):
                    refusal = self.refusal(MODEL_LABORATORY_FILE_VERSION, "write", [[version.id], values])

                    self.assertEqual(refusal, (USER_ERROR, NEVER_CHANGES))
            with self.subTest(user=user.login, call="unlink"):
                name, _message = self.refusal(MODEL_LABORATORY_FILE_VERSION, "unlink", [[version.id]])

                self.assertEqual(name, ACCESS_ERROR)
        self.assertTrue(version.exists())
        self.assertEqual((version.sha256, version.size), kept)
