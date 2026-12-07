from unittest.mock import patch

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from .laboratory_files_case import stored_content
from .result_case import ResultCase
from odoo.addons.sol_laboratory.constants.laboratory_files import MEMBER_ROLE, RAW_DATA, SYNCED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_CONTENT,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FOLDER,
    MODEL_MEASUREMENT_UNIT,
    MODEL_RESULT_FILE_FORMAT,
)
from odoo.addons.sol_laboratory.constants.result_files import DECIMAL_COMMA, SEMICOLON
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

# What a member of the sample's folders needs: the laboratory files permission and the sample.
MEMBER_PERMISSIONS = ("sample.read.all", "laboratory_folder.create.all")


@tagged("post_install", "-at_install")
class TestResultSource(ResultCase):
    """The tester's lead result is measured on the fast machine, which saves its concentrations in ppb to the raw data
    folder of the sample, in a format whose lead column the result reads in its own unit."""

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
        cls.ppb = cls.env[MODEL_MEASUREMENT_UNIT].create(
            {"name": "ppb", "category_id": cls.unit.category_id.id, "factor": cls.unit.factor * 0.001}
        )
        cls.format = cls.env[MODEL_RESULT_FILE_FORMAT].create(
            {
                "name": "AAS concentrations",
                "sample_column": "mau",
                "column_ids": [Command.create({"parameter_id": cls.parameter.id, "column": "nong_do_ppb"})],
            }
        )
        cls.column = cls.format.column_ids
        cls.column.unit_id = cls.ppb
        cls.fast.result_file_format_id = cls.format
        cls.contents = {}

    def setUp(self):
        super().setUp()
        contents = self.contents

        def read_bytes(content):
            return contents[content.sha256]

        patcher = patch.object(type(self.env[MODEL_LABORATORY_CONTENT]), "_read_bytes", read_bytes)
        patcher.start()
        self.addCleanup(patcher.stop)

    def save(self, text, path="AAS/Pb.csv", folder=None):
        """The file holding the text, saved by the tester's computer."""
        content = stored_content(self.env, text)
        self.contents[content.sha256] = text.encode()
        file = self.env[MODEL_LABORATORY_FILE]._get_or_create(folder or self.raw_data, path)
        file._add_version(content=content, source=SYNCED, user=self.tester.user_id)
        return file

    def measured(self, **values):
        """The tester's draft result measured on the fast machine."""
        result = self.enter(**{"value": False, **values})
        result.sudo().machine_id = self.fast
        return result

    def read(self, result, file):
        result.action_read_file_value(file.id)

    def link(self, result, file):
        file.with_user(self.tester.user_id).with_context(test_result_id=result.id).action_link_to_result()

    def table(self, *rows):
        return "mau,dien_tich,nong_do_ppb\n" + "".join(f"{row}\n" for row in rows)

    def test_reads_the_value_of_the_sample_in_the_result_unit_and_links_the_file(self):
        result = self.measured()
        file = self.save(self.table("PTN.OTHER.1,100,9.9", f"{self.sample.code},918,3.02"))
        self.read(result, file)
        self.assertAlmostEqual(result.value, 0.00302, places=12)
        self.assertEqual(result.source_line, 3)
        self.assertEqual(result.source_version_id, file.current_version_id)
        self.assertIn(file.current_version_id, result.file_version_ids)

    def test_column_names_without_diacritics_and_lab_codes_without_dots(self):
        self.format.write({"delimiter": SEMICOLON, "decimal_separator": DECIMAL_COMMA, "sample_column": "Mẫu"})
        self.column.column = "Nồng độ (ppb)"
        code = assert_instance(self.sample.code, str).replace(".", "-")
        result = self.measured()
        self.read(result, self.save(f"mau;dien_tich;nong_do_ppb\n{code};918;3,02\n"))
        self.assertAlmostEqual(result.value, 0.00302, places=12)

    def test_a_column_without_unit_is_in_the_result_unit(self):
        self.column.unit_id = False
        result = self.measured()
        self.read(result, self.save(self.table(f"{self.sample.code},918,0.008")))
        self.assertEqual(result.value, 0.008)

    def test_typing_the_value_forgets_where_it_was_read_and_keeps_the_link(self):
        result = self.measured()
        file = self.save(self.table(f"{self.sample.code},918,3.02"))
        self.read(result, file)
        result.value = 0.004
        self.assertFalse(result.source_version_id)
        self.assertFalse(result.source_line)
        self.assertIn(file.current_version_id, result.file_version_ids)

    def test_unlinking_the_file_forgets_where_the_value_was_read(self):
        result = self.measured()
        file = self.save(self.table(f"{self.sample.code},918,3.02"))
        self.read(result, file)
        result.file_version_ids = [Command.unlink(assert_instance(file.current_version_id.id, int))]
        self.assertFalse(result.source_version_id)
        self.assertAlmostEqual(result.value, 0.00302, places=12)

    def test_the_source_is_set_only_by_reading(self):
        result = self.measured()
        file = self.save(self.table(f"{self.sample.code},918,3.02"))
        self.link(result, file)
        with self.assertRaises(UserError):
            result.source_version_id = file.current_version_id

    def test_refuses_what_it_cannot_read(self):
        cases = {
            "no row": self.table("PTN.OTHER.1,100,9.9"),
            "two rows": self.table(f"{self.sample.code},918,3.02", f"{self.sample.code},920,3.1"),
            "not a number": self.table(f"{self.sample.code},918,<0.5"),
            "no column": f"mau,dien_tich\n{self.sample.code},918\n",
        }
        for number, (case, text) in enumerate(cases.items()):
            with self.subTest(case):
                result = self.measured()
                with self.assertRaises(UserError):
                    self.read(result, self.save(text, path=f"AAS/Pb-{number}.csv"))
                self.assertIs(result.value, False)
                self.assertFalse(result.source_version_id)
                self.assertFalse(result.file_version_ids)

    def test_refuses_a_file_that_is_not_a_table(self):
        result = self.measured()
        with self.assertRaises(UserError):
            self.read(result, self.save("binary", path="AAS/Pb.xlsx"))

    def test_refuses_a_machine_without_format(self):
        result = self.measured()
        result.sudo().machine_id = self.slow
        with self.assertRaises(UserError):
            self.read(result, self.save(self.table(f"{self.sample.code},918,3.02")))

    def test_reads_only_files_of_the_sample_folders(self):
        other = self.env[MODEL_LABORATORY_FOLDER].create({"name": "Other", "owner_id": self.tester.user_id.id})
        result = self.measured()
        with self.assertRaises(ValidationError):
            self.read(result, self.save(self.table(f"{self.sample.code},918,3.02"), path="other.csv", folder=other))

    def test_a_machine_requiring_raw_data_refuses_sending_without_a_linked_file(self):
        self.fast.raw_data_required = True
        result = self.measured(value=0.008)
        with self.assertRaises(UserError):
            self.send(result)
        self.link(result, self.save(self.table(f"{self.sample.code},918,8")))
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

    def test_a_sent_result_reads_no_value(self):
        result = self.measured()
        file = self.save(self.table(f"{self.sample.code},918,8"))
        self.read(result, file)
        self.send(result)
        with self.assertRaises(UserError):
            self.read(result, file)

    def test_warns_when_the_file_read_is_saved_again(self):
        result = self.measured()
        file = self.save(self.table(f"{self.sample.code},918,3.02"))
        self.read(result, file)
        self.assertFalse(result.source_outdated)
        self.save(self.table(f"{self.sample.code},918,3.10"))
        result.invalidate_recordset(["source_outdated"])
        self.assertTrue(result.source_outdated)
