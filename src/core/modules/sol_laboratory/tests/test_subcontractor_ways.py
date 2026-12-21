from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests import Form, new_test_user, tagged
from odoo.tests.form import O2MProxy

from .assertions import assert_instance
from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD, MODEL_SAMPLE_TYPE, MODEL_SUBCONTRACTOR

ADD_WAY_ACTION = "sol_laboratory.action_medilab_parameter_method_subcontracted"
EDIT_WAY_BUTTON = "action_edit_subcontracted"
WAY_PERMISSIONS = (
    "sol_laboratory.group_permission_parameter_method_create_all",
    "sol_laboratory.group_permission_parameter_method_edit_all",
    "sol_laboratory.group_permission_parameter_method_sample_type_create_all",
    "sol_laboratory.group_permission_parameter_method_sample_type_edit_all",
)


@tagged("post_install", "-at_install")
class TestSubcontractorWays(MasterDataCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.subcontractor = cls.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"})
        cls.sample_type = cls.env[MODEL_SAMPLE_TYPE].create({"name": "River water"})
        cls.offer(cls.parameter, cls.sample_type)
        cls.way_keeper = new_test_user(
            cls.env, login="way.keeper", groups=",".join(("base.group_user", *WAY_PERMISSIONS))
        )
        cls.reader = new_test_user(cls.env, login="way.reader", groups="base.group_user")

    def subcontractor_form(self, user):
        arch = self.env[MODEL_SUBCONTRACTOR].with_user(user).get_views([(False, "form")])["views"]["form"]["arch"]
        return etree.fromstring(arch)

    def tab_buttons(self, user):
        return [
            button.get("name")
            for button in self.subcontractor_form(user).iterfind(".//page[@name='parameters']//button")
        ]

    def test_way_permissions_add_and_edit_a_subcontracted_way(self):
        add = self.env.ref(ADD_WAY_ACTION)
        self.assertEqual(self.tab_buttons(self.way_keeper), [str(add.id), EDIT_WAY_BUTTON])
        self.assertEqual(self.subcontractor_form(self.way_keeper).get("edit"), "False")

        ways = self.env[MODEL_PARAMETER_METHOD].with_user(self.way_keeper)
        with Form(ways.with_context(default_subcontractor_id=self.subcontractor.id)) as form:
            form.parameter_id = self.parameter
            form.method_id = self.method
            form.turnaround_days = 7
            with assert_instance(form.applicability_ids, O2MProxy).new() as applicability:
                applicability.sample_type_id = self.sample_type
                applicability.unit_id = self.unit
        way = form.record

        self.assertEqual(self.subcontractor.parameter_method_ids, way)
        self.assertEqual(way.applicability_ids.sample_type_id, self.sample_type)
        self.assertFalse(way.department_id)

        edit = way.with_user(self.way_keeper).action_edit_subcontracted()
        self.assertEqual((edit["res_model"], edit["res_id"], edit["target"]), (MODEL_PARAMETER_METHOD, way.id, "new"))
        with Form(ways.with_context(edit["context"]).browse(assert_instance(way.id, int))) as form:
            form.turnaround_days = 10
        self.assertEqual(way.turnaround_days, 10)
        self.assertEqual(self.subcontractor.write_uid, self.env.user)

    def test_without_way_permissions_the_tab_stays_read_only(self):
        self.assertEqual(self.tab_buttons(self.reader), [])
        ways = self.env[MODEL_PARAMETER_METHOD].with_user(self.reader)
        values = {
            "parameter_id": self.parameter.id,
            "method_id": self.method.id,
            "subcontractor_id": self.subcontractor.id,
        }

        with self.assertRaises(AccessError):
            ways.create(values)
        way = self.env[MODEL_PARAMETER_METHOD].create(values)
        with self.assertRaises(AccessError):
            way.with_user(self.reader).write({"turnaround_days": 10})
