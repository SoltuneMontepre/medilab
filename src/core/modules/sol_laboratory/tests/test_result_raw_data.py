from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .laboratory_files_case import stored_content
from .result_case import ResultCase
from odoo.addons.sol_laboratory.constants.laboratory_files import MEMBER_ROLE, RAW_DATA, SYNCED
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_FILE, MODEL_LABORATORY_FOLDER

# What a member of the sample's folders needs: the laboratory files permission and the sample.
MEMBER_PERMISSIONS = ("sample.read.all", "laboratory_folder.create.all")


@tagged("post_install", "-at_install")
class TestResultRawData(ResultCase):
    """The tester's lead result is measured on the fast machine, which saves its raw data to the raw data folder of the
    sample."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.grant(cls.tester, *MEMBER_PERMISSIONS)
        cls.grant(cls.head, *MEMBER_PERMISSIONS)
        cls.sample._create_laboratory_folders(cls.head.user_id)
        folders = cls.env[MODEL_LABORATORY_FOLDER].search([("sample_id", "=", cls.sample.id)])
        for folder in folders.filtered(lambda folder: cls.tester.user_id not in folder.member_ids.user_id):
            folder.member_ids = [Command.create({"user_id": cls.tester.user_id.id, "role": MEMBER_ROLE})]
        cls.raw_data = folders.filtered(lambda folder: folder.category == RAW_DATA)

    def save(self, text, path="AAS/Pb.csv"):
        """The file holding the text, saved by the tester's computer."""
        file = self.env[MODEL_LABORATORY_FILE]._get_or_create(self.raw_data, path)
        file._add_version(content=stored_content(self.env, text), source=SYNCED, user=self.tester.user_id)
        return file

    def measured(self, **values):
        """The tester's draft result measured on the fast machine."""
        result = self.enter(**{"value": False, **values})
        result.sudo().machine_id = self.fast
        return result

    def link(self, result, file):
        file.with_user(self.tester.user_id).with_context(test_result_id=result.id).action_link_to_result()

    def test_a_machine_requiring_raw_data_refuses_sending_without_a_linked_file(self):
        self.fast.raw_data_required = True
        result = self.measured(value=0.008)
        with self.assertRaises(UserError):
            self.send(result)
        self.link(result, self.save(f"mau,nong_do_ppb\n{self.sample.code},8\n"))
        self.send(result)
        self.assertEqual(result.status, "requested")

    def test_a_result_typed_on_the_phone_is_sent_without_raw_data(self):
        self.fast.raw_data_required = True
        result = self.measured(value=0.008)
        self.as_person(result, self.tester)._sign_from_phone({"warnings_acknowledged": True})
        self.assertEqual(result.status, "requested")

    def test_a_machine_not_requiring_raw_data_sends_without_it(self):
        result = self.measured(value=0.008)
        self.send(result)
        self.assertEqual(result.status, "requested")
