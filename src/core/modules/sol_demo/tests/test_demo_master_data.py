from pathlib import Path

from odoo.fields import Command
from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged
from odoo.tools import SQL, convert_file

from odoo.addons.sol_commerce.constants.models import (
    MODEL_PARAMETER_PRICE,
    MODEL_PRODUCT_TEMPLATE,
    MODEL_SERVICE_PACKAGE,
    MODEL_SUBCONTRACT_COST,
)
from odoo.addons.sol_demo.demo_master_data import COMPANY, GC_NUMBERS, JOB_TITLES
from odoo.addons.sol_demo.demo_plan_revisions import GC_METHOD_NAMES, GC_PRICE, GC_TURNAROUND
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CUSTOMER,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_PERSON,
    MODEL_RES_PARTNER,
    MODEL_SUBCONTRACTOR,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.79.0"
EARLIER_VERSION = "20.0.1.77.0"
VIETNAMESE = "vi_VN"
CUSTOMERS = ("an_phu", "green_farm", "pham_van_long", "nuoc_sach", "minh", "nong_san_registered")
GC_TESTERS = tuple(f"sol_demo.demo_person_gc_{number}_tester" for number in GC_NUMBERS)


@tagged("post_install", "-at_install")
class TestDemoMasterData(TransactionCase):
    def ref(self, model, xml_id):
        return reference_as(self.env[model].with_context(active_test=False), f"sol_demo.{xml_id}")

    def way_of(self, parameter):
        return self.env[MODEL_PARAMETER_METHOD].search([("parameter_id", "=", parameter.id)])

    def product_of(self, field_name, record):
        return self.env[MODEL_PRODUCT_TEMPLATE].search([(field_name, "=", record.id)])

    def test_the_company_prints_its_tax_code_address_and_contacts(self):
        company = self.env.ref("base.main_company")

        for field_name, value in COMPANY.items():
            with self.subTest(field=field_name):
                self.assertEqual(company[field_name], value)
        self.assertRegex(company.email or "", r"\.example$")

    def test_vietnamese_customers_use_vietnamese_but_the_one_the_browser_tests_sign_in_as(self):
        for name in CUSTOMERS:
            customer = self.ref(MODEL_CUSTOMER, f"demo_customer_{name}")
            with self.subTest(customer=customer.partner_id.name):
                self.assertEqual(customer.partner_id.lang, "en_US" if name == "an_phu" else VIETNAMESE)

    def test_the_gc_parameters_can_be_ordered_and_tested_by_two_chemists(self):
        chemistry = self.env.ref("sol_demo.demo_hr_department_chemistry")
        for number in GC_NUMBERS:
            parameter = self.ref(MODEL_TEST_PARAMETER, f"demo_test_parameter_gc_{number}")
            with self.subTest(parameter=parameter.name):
                way = self.way_of(parameter)
                self.assertEqual(way.turnaround_days, GC_TURNAROUND)
                self.assertEqual(way.method_id.with_context(lang=VIETNAMESE).name, GC_METHOD_NAMES[number])
                product = self.product_of("parameter_id", parameter)
                self.assertTrue(product.sale_ok)
                self.assertEqual(product.list_price, GC_PRICE)
                people = self.env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", parameter.id)]).person_id
                self.assertEqual(len(people), 2)
                self.assertEqual(people.department_id, chemistry)

    def test_every_subcontracted_way_in_use_has_a_cost(self):
        saigon = self.ref(MODEL_PARAMETER_METHOD, "demo_parameter_method_lead_saigon")

        self.assertTrue(self.env[MODEL_SUBCONTRACT_COST].search([("parameter_method_id", "=", saigon.id)]).cost)

    def test_subcontractors_in_use_have_their_contact_details_and_keep_their_deliberate_gaps(self):
        for xml_id in ("demo_subcontractor_southern_residue", "demo_subcontractor_saigon_analytical"):
            subcontractor = self.ref(MODEL_SUBCONTRACTOR, xml_id)
            with self.subTest(subcontractor=subcontractor.name):
                self.assertRegex(subcontractor.email or "", r"\.example$")
                self.assertTrue(subcontractor.phone and subcontractor.contract_reference)
                self.assertRegex(subcontractor.contact_person_id.email or "", r"\.example$")
        coastal = self.ref(MODEL_SUBCONTRACTOR, "demo_subcontractor_coastal_analytics")
        self.assertRegex(coastal.email or "", r"\.example$")
        self.assertFalse(self.ref(MODEL_SUBCONTRACTOR, "demo_subcontractor_southern_residue").accreditation_expiry)
        self.assertFalse(self.ref(MODEL_SUBCONTRACTOR, "demo_subcontractor_mekong_food_testing").active)

    def test_every_person_has_a_job_title(self):
        for xml_id in (*JOB_TITLES, *GC_TESTERS):
            person = reference_as(self.env[MODEL_PERSON], xml_id)
            with self.subTest(person=person.name):
                self.assertTrue(person.job_title)

    def test_the_surface_water_package_is_sold_on_surface_water_with_in_house_ways(self):
        package = self.ref(MODEL_SERVICE_PACKAGE, "demo_service_package_surface_water")
        surface_water = self.env.ref("sol_demo.demo_sample_type_surface_water")

        self.assertTrue(self.product_of("service_package_id", package).sale_ok)
        self.assertIn(surface_water, package.sample_type_ids)
        for parameter in package.line_ids.parameter_id:
            with self.subTest(parameter=parameter.name):
                self.assertFalse(parameter._default_way(surface_water).subcontractor_id)


@tagged("post_install", "-at_install")
class TestDemoMasterDataMigration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # An older database: what the demo gives now is missing or as the earlier demo left it.
        cls.company = env.ref("base.main_company")
        cls.company.write(dict.fromkeys(COMPANY, False))
        cls.green_farm = env.ref("sol_demo.demo_res_partner_green_farm")
        cls.green_farm.lang = "en_US"
        cls.southern = reference_as(env[MODEL_SUBCONTRACTOR], "sol_demo.demo_subcontractor_southern_residue")
        cls.southern.write({"phone": False, "email": False, "contract_reference": False})
        cls.lab_head = reference_as(env[MODEL_PERSON], "sol_demo.demo_person_lab_head")
        cls.lab_head.job_title = False
        cls.parameter = cls._older_gc_parameter()
        cls.saigon_way = cls._older_saigon_way()

    @classmethod
    def _point(cls, name, record):
        cls.env["ir.model.data"].search([("module", "=", "sol_demo"), ("name", "=", name)]).res_id = record.id
        cls.env.flush_all()
        cls.env.transaction.invalidate_ormcache()

    @classmethod
    def _older_gc_parameter(cls):
        """A GC parameter as the earlier demo created it: no turnaround, price, Vietnamese names or second tester."""
        env = cls.env
        chemistry = env.ref("sol_demo.demo_hr_department_chemistry")
        current = reference_as(env[MODEL_TEST_PARAMETER], "sol_demo.demo_test_parameter_gc_2")
        method = env[MODEL_PARAMETER_METHOD].search([("parameter_id", "=", current.id)]).method_id
        env.flush_all()
        env.cr.execute(
            SQL(
                "UPDATE %s SET name = jsonb_build_object('en_US', name->>'en_US') WHERE id = %s",
                SQL.identifier(env[MODEL_TESTING_METHOD]._table),
                method.id,
            )
        )
        env.invalidate_all()
        parameter = env[MODEL_TEST_PARAMETER].create(
            {
                "name": "Diazinon (older)",
                "group_ids": [Command.set(current.group_ids.ids)],
                "main_group_id": current.main_group_id.id,
            }
        )
        env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": parameter.id, "method_id": method.id, "department_id": chemistry.id}
        )
        tester = env[MODEL_PERSON].create({"name": "Võ Thị Mai", "department_id": chemistry.id})
        env[MODEL_PARAMETER_AUTHORIZATION].create({"person_id": tester.id, "parameter_id": parameter.id})
        cls._point("demo_test_parameter_gc_2", parameter)
        cls._point("demo_person_gc_2_tester", tester)
        return parameter

    @classmethod
    def _older_saigon_way(cls):
        """The Sài Gòn lead way as the earlier demo created it: no cost, and its company and contact without e-mail."""
        env = cls.env
        company = env[MODEL_RES_PARTNER].create({"name": "Công ty TNHH Phân tích Sài Gòn (older)", "is_company": True})
        contact = env[MODEL_RES_PARTNER].create({"name": "Trần Văn Khoa", "parent_id": company.id})
        saigon = env[MODEL_SUBCONTRACTOR].create(
            {"partner_id": company.id, "contact_person_id": contact.id, "accreditation_number": "VILAS 9006"}
        )
        current = reference_as(env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_lead_saigon")
        way = env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": current.parameter_id.id, "method_id": current.method_id.id, "subcontractor_id": saigon.id}
        )
        cls._point("demo_subcontractor_saigon_analytical", saigon)
        cls._point("demo_parameter_method_lead_saigon", way)
        return way

    def _migrate(self):
        self.assertTrue(
            (MIGRATIONS / "post-migrate.py").is_file(), "The demo master data upgrade migration must exist."
        )
        load_script(str(MIGRATIONS / "post-migrate.py"), "demo_master_data_post").migrate(self.env.cr, EARLIER_VERSION)
        self.env.invalidate_all()

    def _gc_records(self):
        """The price, authorizations and cost the migration may add for the older records."""
        return (
            self.env[MODEL_PARAMETER_PRICE].search([("parameter_id", "=", self.parameter.id)]),
            self.env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", self.parameter.id)]),
            self.env[MODEL_SUBCONTRACT_COST].search([("parameter_method_id", "=", self.saigon_way.id)]),
        )

    def test_upgrade_fills_what_an_older_database_lacks_once(self):
        self._migrate()

        self.assertEqual({field_name: self.company[field_name] for field_name in COMPANY}, COMPANY)
        self.assertEqual(self.green_farm.lang, VIETNAMESE)
        self.assertTrue(self.southern.phone and self.southern.email and self.southern.contract_reference)
        self.assertEqual(self.lab_head.job_title, JOB_TITLES["sol_demo.demo_person_lab_head"])
        way = self.env[MODEL_PARAMETER_METHOD].search([("parameter_id", "=", self.parameter.id)])
        self.assertEqual(way.turnaround_days, GC_TURNAROUND)
        self.assertEqual(way.method_id.with_context(lang=VIETNAMESE).name, GC_METHOD_NAMES[2])
        self.assertTrue(self.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", self.parameter.id)]).sale_ok)
        price, authorizations, cost = self._gc_records()
        self.assertEqual(price.list_price, GC_PRICE)
        self.assertIn(self.env.ref("sol_demo.demo_person_tester"), authorizations.person_id)
        self.assertEqual(len(authorizations), 2)
        self.assertTrue(cost.cost)
        self.assertTrue(
            self.saigon_way.subcontractor_id.email and self.saigon_way.subcontractor_id.contact_person_id.email
        )

        self._migrate()

        self.assertEqual(self._gc_records(), (price, authorizations, cost))

    def test_upgrade_keeps_what_people_set_and_adds_no_second_record(self):
        chemistry = self.env.ref("sol_demo.demo_hr_department_chemistry")
        self.company.phone = "028 1111 2222"
        self.lab_head.job_title = "Giám đốc Trung tâm"
        way = self.env[MODEL_PARAMETER_METHOD].search([("parameter_id", "=", self.parameter.id)])
        way.turnaround_days = 8
        way.method_id.with_context(lang=VIETNAMESE).name = "Xác định diazinon bằng GC-ECD"
        self.env[MODEL_PARAMETER_PRICE].create(
            {
                "parameter_id": self.parameter.id,
                "tax_id": self.env.ref("sol_demo.demo_tax_vat10").id,
                "period_ids": [Command.create({"valid_from": "2025-01-01", "list_price": 500000})],
            }
        )
        self.env[MODEL_PARAMETER_AUTHORIZATION].create(
            {"person_id": self.env.ref("sol_demo.demo_person_tester").id, "parameter_id": self.parameter.id}
        )
        self.env[MODEL_SUBCONTRACT_COST].create({"parameter_method_id": self.saigon_way.id, "cost": 210000})
        self.assertEqual(self.env.ref("sol_demo.demo_person_tester").department_id, chemistry)

        self._migrate()

        self.assertEqual(self.company.phone, "028 1111 2222")
        self.assertEqual(self.lab_head.job_title, "Giám đốc Trung tâm")
        self.assertEqual(way.turnaround_days, 8)
        self.assertEqual(way.method_id.with_context(lang=VIETNAMESE).name, "Xác định diazinon bằng GC-ECD")
        price, authorizations, cost = self._gc_records()
        self.assertEqual(price.list_price, 500000)
        self.assertEqual(len(authorizations), 2)
        self.assertEqual(cost.cost, 210000)

    def test_a_package_a_person_made_with_the_demo_code_is_kept_when_the_data_file_loads(self):
        package = reference_as(self.env[MODEL_SERVICE_PACKAGE], "sol_demo.demo_service_package_surface_water")
        # The package was made by hand on a database the demo package came to later.
        self.env["ir.model.data"].search(
            [("module", "=", "sol_demo"), ("name", "=", "demo_service_package_surface_water")]
        ).unlink()

        load_script(str(MIGRATIONS / "pre-migrate.py"), "demo_master_data_pre").migrate(self.env.cr, EARLIER_VERSION)
        convert_file(self.env, "sol_demo", "data/sol_commerce/service_package.xml", {}, mode="update", noupdate=True)

        self.assertEqual(self.env.ref("sol_demo.demo_service_package_surface_water"), package)
        self.assertEqual(self.env[MODEL_SERVICE_PACKAGE].search_count([("code", "=", package.code)]), 1)
