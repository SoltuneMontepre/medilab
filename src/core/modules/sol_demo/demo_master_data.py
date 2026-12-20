from .demo_dispatch_delivery import complete_saigon
from .demo_plan_revisions import complete_gc_parameter
from odoo.addons.sol_commerce.constants.models import MODEL_SERVICE_PACKAGE
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_RES_PARTNER, MODEL_SUBCONTRACTOR
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# The details res_company.xml gives the demo company.
COMPANY = {
    "vat": "0318620478",
    "street": "218 Lý Thường Kiệt",
    "street2": "Phường Diên Hồng",
    "zip": "70000",
    "phone": "028 3868 2468",
    "email": "info@medilab.example",
}
# The customers res_partner.xml gives Vietnamese, which an earlier demo left in English.
VIETNAMESE_CUSTOMERS = (
    "demo_res_partner_green_farm",
    "demo_res_partner_pham_van_long",
    "demo_res_partner_minh",
    "demo_res_partner_nong_san_registered",
)
# The contact details res_partner.xml gives the subcontractors and their contact people.
SUBCONTRACTOR_CONTACTS = {
    "demo_res_partner_coastal_analytics": {"email": "contact@coastal-analytics.example"},
    "demo_res_partner_coastal_analytics_contact": {"email": "minh.tran@coastal-analytics.example"},
    "demo_res_partner_southern_residue": {"phone": "+84 28 3829 0003", "email": "contact@southern-residue.example"},
    "demo_res_partner_southern_residue_contact": {"email": "hoa.le@southern-residue.example"},
}
# The contract subcontractor.xml gives Công ty TNHH Eurofins Sắc Ký Hải Đăng.
SOUTHERN_RESIDUE_CONTRACT = "HD-2025/09"
# The job title person.xml gives each person.
JOB_TITLES = {
    "sol_laboratory.person_administrator": "Quản trị viên hệ thống",
    "sol_demo.demo_person_administrator": "Quản trị viên hệ thống",
    "sol_demo.demo_person_sales": "Nhân viên kinh doanh",
    "sol_demo.demo_person_sales_2": "Nhân viên kinh doanh",
    "sol_demo.demo_person_head_of_sales": "Trưởng phòng Kinh doanh",
    "sol_demo.demo_person_accountant": "Kế toán",
    "sol_demo.demo_person_sample_delivery_staff": "Nhân viên giao nhận mẫu",
    "sol_demo.demo_person_tester": "Tổ trưởng Dư lượng thuốc bảo vệ thực vật",
    "sol_demo.demo_person_head_of_chemistry": "Trưởng phòng Hóa học",
    "sol_demo.demo_person_lab_head": "Giám đốc",
    "sol_demo.demo_person_auditor": "Kiểm toán viên",
    "sol_demo.demo_person_microbiology_tester": "Tổ trưởng Vi sinh vật gây bệnh",
    "sol_demo.demo_person_chemistry_tester": "Tổ trưởng Kim loại nặng",
    "sol_demo.demo_person_head_of_microbiology": "Trưởng phòng Vi sinh",
    "sol_demo.demo_person_backup_signer": "Phó phòng Hóa học",
}
# The machine numbers of the GC scenarios of demo_plan_revisions and demo_preemptions.
GC_NUMBERS = (2, 3, 4, 5, 6)
# The packages service_package.xml adds, by the code that makes them unique.
PACKAGES = {"demo_service_package_surface_water": "NDC-04"}


def adopt_packages(env):
    """Give the demo XML id to a package a person created by hand with the code of a demo package, so the data file
    keeps that package instead of creating a second one with the same code."""
    data = env["ir.model.data"]
    packages = env[MODEL_SERVICE_PACKAGE].with_context(active_test=False)
    for name, code in PACKAGES.items():
        if data.search_count([("module", "=", "sol_demo"), ("name", "=", name)]):
            continue
        package = packages.search([("code", "=", code)], limit=1)
        if package:
            data.create(
                {
                    "module": "sol_demo",
                    "name": name,
                    "model": MODEL_SERVICE_PACKAGE,
                    "res_id": package.id,
                    "noupdate": True,
                }
            )


def use_vietnamese(env):
    """Give every demo user whose language is still English or empty Vietnamese, the language the demo now seeds."""
    user_ids = env["ir.model.data"].search([("module", "=", "sol_demo"), ("model", "=", "res.users")]).mapped("res_id")
    users = env["res.users"].with_context(active_test=False).browse(user_ids).exists()
    users.filtered(lambda user: user.lang in (False, "en_US")).partner_id.write({"lang": "vi_VN"})


def complete_master_data(env):
    """Give a demo database installed earlier the master data the demo now seeds: the company's details, Vietnamese
    for the Vietnamese customers, the subcontractors' contact details and the Vinacontrol lead cost, a turnaround, a
    price and a second tester for the GC parameters, and a job title for every person. Only a value still empty, or a
    customer's language still the English the earlier demo gave, is changed; a record already there is not added."""
    company = env.ref("base.main_company")
    company.write({field: value for field, value in COMPANY.items() if not company[field]})
    partners = env[MODEL_RES_PARTNER].with_context(active_test=False)
    for name in VIETNAMESE_CUSTOMERS:
        partner = reference_as(partners, f"sol_demo.{name}", raise_if_not_found=False)
        if partner and partner.lang in (False, "en_US"):
            partner.lang = "vi_VN"
    for name, values in SUBCONTRACTOR_CONTACTS.items():
        partner = reference_as(partners, f"sol_demo.{name}", raise_if_not_found=False)
        if partner:
            partner.write({field: value for field, value in values.items() if not partner[field]})
    southern = reference_as(
        env[MODEL_SUBCONTRACTOR].with_context(active_test=False),
        "sol_demo.demo_subcontractor_southern_residue",
        raise_if_not_found=False,
    )
    if southern and not southern.contract_reference:
        southern.contract_reference = SOUTHERN_RESIDUE_CONTRACT
    complete_saigon(env)
    for number in GC_NUMBERS:
        complete_gc_parameter(env, number)
    people = env[MODEL_PERSON].with_context(active_test=False)
    for xml_id, title in JOB_TITLES.items():
        person = reference_as(people, xml_id, raise_if_not_found=False)
        if person and not person.job_title:
            person.job_title = title
