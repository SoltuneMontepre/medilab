# The demo's accreditation, registration and designation records and its onboarding examples follow real
# organisations now. Their records load without updates, so their external ids are renamed here, and the records that
# still hold what the demo gave are loaded again from the data files: the post-migration loads them without updates again.
RENAMED = {
    "demo_onboarding_organisation_medilab": "demo_onboarding_organisation_chan_nam",
    "demo_onboarding_staged_record_certificate_vilas_9901_earlier": "demo_onboarding_staged_record_certificate_vilas_677_earlier",
    "demo_onboarding_staged_record_certificate_vilas_9001": "demo_onboarding_staged_record_certificate_vilas_677",
    "demo_onboarding_staged_record_certificate_vilas_9000": "demo_onboarding_staged_record_certificate_vilas_238",
    "demo_onboarding_staged_record_certificate_vilas_9901": "demo_onboarding_staged_record_certificate_vilas_1257",
}
OLD_ORGANISATION_PAGE = "https://www.boa.gov.vn/vi/timkiem/tochuc/9901"
# The demo certificates still under the number the demo gave them, unless their new number is taken.
CERTIFICATE_CODES = {
    "demo_accreditation_certificate_valid": ("VILAS 9001", "VILAS 677"),
    "demo_accreditation_certificate_testing_registration": ("0125/2026/ĐKTN-HN", "9001/GCN-UBND"),
    "demo_accreditation_certificate_designation": ("007/2025/HN-KNTP", "02/2026/SATTP-KNTP"),
    "demo_accreditation_certificate_environmental_monitoring": ("VIMCERTS 9001", "VIMCERTS 001"),
}
# Each other record, with the table it is kept in and the condition under which it still holds what the demo gave.
RELOADED = {
    "demo_onboarding_organisation_chan_nam": ("medilab_onboarding_organisation", "record.external_key = '9901'"),
    "demo_onboarding_snapshot_organisation_earlier": (
        "medilab_onboarding_snapshot",
        "record.checksum = '0d34a468a8b48296e0dd2bdfe8f81adc10fb5816178daa25460e916453f7360a'",
    ),
    "demo_onboarding_snapshot_organisation": (
        "medilab_onboarding_snapshot",
        "record.checksum = '5cbd44186041b4e220af2024c657fa1f15d5c52680efd6b79e16d35528122ce5'",
    ),
    "demo_onboarding_snapshot_food": (
        "medilab_onboarding_snapshot",
        "record.checksum = 'bf29c575b5dfeb9c3efb537eaa5a8970f9624811396b72167f47cec69502ec05'",
    ),
    "demo_onboarding_snapshot_environment": (
        "medilab_onboarding_snapshot",
        "record.checksum = 'd10967134b53df3fd943f9dbc9f63cbc10d4f690905c06f55fb82e2d49eb611d'",
    ),
    "demo_onboarding_snapshot_cosmetics": (
        "medilab_onboarding_snapshot",
        "record.checksum = 'ff307ea8f645ef5d3b0eb48f9c8e0779e34337ff9f83d8e6ffc20c079a6a08dd'",
    ),
    "demo_ir_attachment_onboarding_organisation_earlier": ("ir_attachment", f"record.name = '{OLD_ORGANISATION_PAGE}'"),
    "demo_ir_attachment_onboarding_organisation": ("ir_attachment", f"record.name = '{OLD_ORGANISATION_PAGE}'"),
    "demo_ir_attachment_onboarding_food": (
        "ir_attachment",
        "record.name = 'https://www.boa.gov.vn/vi/timkiem/phamvi/thuc-pham'",
    ),
    "demo_ir_attachment_onboarding_environment": (
        "ir_attachment",
        "record.name = 'https://www.boa.gov.vn/en/search/scope/environment'",
    ),
    "demo_ir_attachment_onboarding_cosmetics": (
        "ir_attachment",
        "record.name = 'https://www.boa.gov.vn/en/search/scope/cosmetics'",
    ),
    "demo_onboarding_staged_record_certificate_vilas_677_earlier": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'VILAS 9901' AND record.state = 'superseded'",
    ),
    "demo_onboarding_staged_record_certificate_vilas_677": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'VILAS 9001' AND record.state = 'accepted'",
    ),
    "demo_onboarding_staged_record_certificate_vilas_238": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'VILAS 9000' AND record.state = 'rejected'",
    ),
    "demo_onboarding_staged_record_certificate_vilas_1257": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'VILAS 9901' AND record.state = 'to_review'",
    ),
    "demo_onboarding_staged_record_testing_method_tcvn_6492": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'VILAS 9901: tcvn 6492 : 2011' AND record.state = 'to_review'",
    ),
    "demo_onboarding_staged_record_testing_method_tcvn_8126": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'VILAS 9901: TCVN 8126:2009' AND record.state = 'to_review'",
    ),
    "demo_onboarding_staged_record_testing_method_tcvn_6658": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'VILAS 9901: TCVN 6658:2000' AND record.state = 'to_review'",
    ),
    "demo_onboarding_staged_record_parameter_method_lead_aas_food": (
        "medilab_onboarding_staged_record",
        "record.external_key = '9901#1' AND record.state = 'accepted'",
    ),
    "demo_onboarding_staged_record_parameter_method_lead_microwave_earlier": (
        "medilab_onboarding_staged_record",
        "record.external_key = '9901#3' AND record.state = 'superseded'",
    ),
    "demo_onboarding_staged_record_parameter_method_lead_microwave": (
        "medilab_onboarding_staged_record",
        "record.external_key = '9901#3' AND record.state = 'to_review'",
    ),
    "demo_onboarding_staged_record_parameter_method_gross_alpha": (
        "medilab_onboarding_staged_record",
        "record.external_key = 'environment#4' AND record.state = 'rejected'",
    ),
    "demo_job_item_onboarding_crawl_pending": (
        "medilab_job_item",
        f"record.item_key LIKE '%%:{OLD_ORGANISATION_PAGE}'",
    ),
}


def migrate(cr, _version):
    for old, new in RENAMED.items():
        cr.execute(
            """
            UPDATE ir_model_data SET name = %s
             WHERE module = 'sol_demo' AND name = %s
               AND NOT EXISTS (SELECT 1 FROM ir_model_data WHERE module = 'sol_demo' AND name = %s)
            """,
            [new, old, new],
        )
    for name, (old, new) in CERTIFICATE_CODES.items():
        cr.execute(
            """
            UPDATE ir_model_data data SET noupdate = FALSE
              FROM medilab_accreditation_certificate record
             WHERE data.module = 'sol_demo' AND data.name = %s AND data.res_id = record.id AND record.code = %s
               AND NOT EXISTS (SELECT 1 FROM medilab_accreditation_certificate WHERE code = %s)
            """,
            [name, old, new],
        )
    for name, (table, condition) in RELOADED.items():
        cr.execute(
            f"""
            UPDATE ir_model_data data SET noupdate = FALSE
              FROM {table} record
             WHERE data.module = 'sol_demo' AND data.name = %s AND data.res_id = record.id AND {condition}
            """,
            [name],
        )
