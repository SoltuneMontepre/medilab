from datetime import date

from .demo_dispatches import BOTTLES, SURFACE_WATER, _accept, _received_tests
from .demo_orders import _xml_id
from odoo.addons.sol_commerce.constants.models import MODEL_SUBCONTRACT_COST
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD, MODEL_SUBCONTRACTOR
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

FAILED_SAMPLE = ("Nước sông Đồng Nai trạm bơm Hóa An",)
FAILED_REASON = "Xe giao mẫu hỏng giữa đường, thùng bảo quản mất lạnh; mẫu được mang về phòng thí nghiệm."
DRAFT_SAMPLE = ("Nước kênh Nhiêu Lộc cầu Thị Nghè",)
TURNAROUNDS = {"demo_parameter_method_lead_aas_subcontracted": 6, "demo_parameter_method_chlorpyrifos_ug": 9}
SAIGON_EMAIL = "contact@saigon-analytical.example"
SAIGON_CONTACT_EMAIL = "khoa.tran@saigon-analytical.example"
# Cost of one lead test by SMEWW 3113B at Vinacontrol Hải Phòng, excluding VAT, a little below Giang Sơn's for the same
# method.
SAIGON_LEAD_COST = 175000
# Last valid day of the accreditation BoA lists for Vinacontrol Hải Phòng, VILAS 196.
VINACONTROL_EXPIRY = date(2029, 2, 23)


def seed_dispatch_delivery(env):
    """The turnaround of the subcontracted ways, a sent lead dispatch to Giang Sơn whose delivery failed, and a draft
    dispatch to Vinacontrol Hải Phòng holding a lead test."""
    if env.ref("sol_demo.demo_subcontract_dispatch_failed_delivery", raise_if_not_found=False):
        return
    for xml_id, days in TURNAROUNDS.items():
        way = env.ref(f"sol_demo.{xml_id}")
        if not way.turnaround_days:
            way.turnaround_days = days
    head = env.ref("sol_demo.demo_res_users_head_of_chemistry")
    courier = env.ref("sol_demo.demo_person_sample_delivery_staff")
    northern = env.ref("sol_demo.demo_parameter_method_lead_aas_subcontracted")

    failed = _received_tests(env, "nuoc_sach", SURFACE_WATER, "lead", FAILED_SAMPLE, BOTTLES)
    dispatch = _accept(head, failed, northern)
    dispatch.write({"courier_id": courier.id})
    dispatch.with_user(head).action_send()
    dispatch.with_user(head)._report_failed_delivery(FAILED_REASON)
    _xml_id(env, "demo_subcontract_dispatch_failed_delivery", dispatch)

    company = env["res.partner"].create(
        {
            "name": "Phòng thí nghiệm Vinacontrol Hải Phòng",
            "is_company": True,
            "city": "Hải Phòng",
            "phone": "028 3822 4455",
            "email": SAIGON_EMAIL,
        }
    )
    contact = env["res.partner"].create(
        {"name": "Trần Văn Khoa", "parent_id": company.id, "function": "QA Manager", "email": SAIGON_CONTACT_EMAIL}
    )
    saigon = env[MODEL_SUBCONTRACTOR].create(
        {
            "partner_id": company.id,
            "contact_person_id": contact.id,
            "accreditation_number": "VILAS 196",
            "accreditation_expiry": VINACONTROL_EXPIRY,
            "contract_reference": "HD-2025/03",
        }
    )
    way = env[MODEL_PARAMETER_METHOD].create(
        {
            "parameter_id": northern.parameter_id.id,
            "method_id": northern.method_id.id,
            "subcontractor_id": saigon.id,
            "turnaround_days": 5,
        }
    )
    env.ref("sol_demo.demo_parameter_method_sample_type_lead_aas_subcontracted_surface_water").copy(
        {"parameter_method_id": way.id, "is_default": False}
    )
    outsourced = _received_tests(env, "nuoc_sach", SURFACE_WATER, "lead", DRAFT_SAMPLE, BOTTLES)
    draft = _accept(head, outsourced, way)
    _xml_id(env, "demo_subcontractor_saigon_analytical", saigon)
    _xml_id(env, "demo_parameter_method_lead_saigon", way)
    _xml_id(env, "demo_subcontract_dispatch_saigon_draft", draft)
    complete_saigon(env)


def complete_saigon(env):
    """Give Vinacontrol Hải Phòng and its contact person their e-mail addresses and its lead way the cost of
    one test, as the other subcontractors have. A value already set is kept, and a way with a cost gets no other."""
    saigon = reference_as(
        env[MODEL_SUBCONTRACTOR], "sol_demo.demo_subcontractor_saigon_analytical", raise_if_not_found=False
    )
    if saigon:
        for partner, email in ((saigon.partner_id, SAIGON_EMAIL), (saigon.contact_person_id, SAIGON_CONTACT_EMAIL)):
            if partner and not partner.email:
                partner.email = email
    way = reference_as(
        env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_lead_saigon", raise_if_not_found=False
    )
    costs = env[MODEL_SUBCONTRACT_COST].with_context(active_test=False)
    if way and not costs.search_count([("parameter_method_id", "=", way.id)]):
        _xml_id(
            env,
            "demo_subcontract_cost_lead_saigon",
            costs.create({"parameter_method_id": way.id, "cost": SAIGON_LEAD_COST}),
        )
