import os
import uuid

from .bootstrap import (
    BOOTSTRAP_MODE_VARIABLE,
    BOOTSTRAP_OWNER_VARIABLE,
    set_bootstrap_state,
)

DEMO_PASSWORD_VARIABLE = "MEDILAB_DEMO_PASSWORD"
DEFAULT_DEMO_PASSWORD = "demo"


def post_init_hook(env):
    if os.environ.get(BOOTSTRAP_MODE_VARIABLE) == "1":
        owner = os.environ.get(BOOTSTRAP_OWNER_VARIABLE, "")
        try:
            uuid.UUID(owner)
        except ValueError as error:
            raise ValueError(f"{BOOTSTRAP_OWNER_VARIABLE} must identify this fresh bootstrap attempt") from error
        set_bootstrap_state(env, {"owner": owner, "status": "pending"})
        return

    seed_demo(env)


def uninstall_hook(env):
    # Without the demo, the laboratory's prints are its own and carry no demo watermark.
    env["res.company"].with_context(active_test=False).search([("demo_watermark", "=", True)]).demo_watermark = False


def seed_demo(env):
    password = os.environ.get(DEMO_PASSWORD_VARIABLE) or DEFAULT_DEMO_PASSWORD
    user_ids = env["ir.model.data"].search([("module", "=", "sol_demo"), ("model", "=", "res.users")]).mapped("res_id")
    for user in env["res.users"].browse(user_ids):
        user.password = password
    from .demo_audit import seed_audit
    from .demo_change_requests import seed_change_requests
    from .demo_cleanup import seed_cleanup
    from .demo_collection_failure import seed_failed_collection
    from .demo_dispatch_delivery import seed_dispatch_delivery
    from .demo_dispatch_notices import seed_dispatch_notices
    from .demo_dispatches import seed_agreed_outsourcing, seed_dispatches, seed_same_method_outsourcing
    from .demo_draft_result_files import seed_draft_result_files
    from .demo_finance import seed_finance
    from .demo_handover_signatures import seed_handover_signatures
    from .demo_laboratory_editing import seed_laboratory_editing
    from .demo_laboratory_file_locks import seed_laboratory_file_locks
    from .demo_laboratory_files import (
        seed_closed_sample_folder,
        seed_laboratory_file_restores,
        seed_laboratory_file_versions,
        seed_laboratory_files,
        seed_sample_folders,
    )
    from .demo_laboratory_uploads import seed_laboratory_uploads
    from .demo_locks import seed_locks
    from .demo_mandatory_notices import seed_mandatory_notices
    from .demo_method_texts import seed_method_texts
    from .demo_move_requests import seed_move_requests
    from .demo_notifications import seed_notifications
    from .demo_order_templates import seed_order_templates
    from .demo_orders import seed_order_payments, seed_orders, seed_request_orders
    from .demo_outsourcing_showcase import seed_outsourcing_showcase
    from .demo_payment_requests import seed_payment_requests
    from .demo_phones import seed_phones
    from .demo_plan_revisions import seed_machine_maintenance, seed_plan_revisions
    from .demo_portal_bell import seed_portal_bell
    from .demo_preemptions import seed_preemptions
    from .demo_priority_reviews import seed_priority_reviews
    from .demo_quotations import seed_dates, seed_quotations, seed_request_details, seed_sampling, seed_selected_ways
    from .demo_report_delivery import seed_report_deliveries
    from .demo_report_templates import seed_document_templates, seed_report_templates
    from .demo_reports import seed_reports
    from .demo_result_files import require_raw_data, seed_result_files
    from .demo_results import seed_assessments, seed_results, seed_started_outside_accreditation, seed_warned_result
    from .demo_sample_portions import seed_sample_portions
    from .demo_signatures import close_signing_windows, seed_signatures
    from .demo_signing import seed_signing
    from .demo_signing_levels import seed_signing_levels
    from .demo_statistics import seed_statistics
    from .demo_subcontractor_upload import seed_subcontractor_upload
    from .demo_support import seed_support
    from .demo_task_names import name_testing_tasks
    from .demo_tracking import seed_tracking

    if not env.company.chart_template:
        # Order lines take their sales tax and advance invoices their journal from the chart of accounts, which a
        # fresh install loads only once every module is installed.
        env["account.chart.template"].try_loading("vn", env.company)
    seed_method_texts(env)
    name_testing_tasks(env)
    seed_signatures(env)
    seed_handover_signatures(env)
    seed_sample_portions(env)
    seed_orders(env)
    seed_order_templates(env)
    seed_quotations(env)
    seed_selected_ways(env)
    seed_sampling(env)
    seed_failed_collection(env)
    seed_dates(env)
    seed_request_details(env)
    seed_results(env)
    seed_assessments(env)
    seed_warned_result(env)
    seed_statistics(env)
    seed_report_templates(env)
    seed_reports(env)
    seed_report_deliveries(env)
    seed_payment_requests(env)
    seed_change_requests(env)
    seed_signing(env)
    seed_tracking(env)
    seed_dispatches(env)
    seed_agreed_outsourcing(env)
    seed_same_method_outsourcing(env)
    seed_dispatch_delivery(env)
    seed_finance(env)
    seed_audit(env)
    seed_locks(env)
    seed_laboratory_files(env)
    seed_laboratory_file_versions(env)
    seed_laboratory_file_restores(env)
    seed_laboratory_file_locks(env)
    seed_laboratory_uploads(env)
    seed_sample_folders(env)
    seed_result_files(env)
    seed_closed_sample_folder(env)
    seed_laboratory_editing(env)
    seed_phones(env)
    seed_notifications(env)
    seed_mandatory_notices(env)
    seed_cleanup(env)
    seed_support(env)
    seed_signing_levels(env)
    seed_plan_revisions(env)
    seed_priority_reviews(env)
    seed_machine_maintenance(env)
    seed_preemptions(env)
    seed_move_requests(env)
    seed_request_orders(env)
    seed_order_payments(env)
    seed_document_templates(env)
    close_signing_windows(env)
    seed_portal_bell(env)
    seed_dispatch_notices(env)
    seed_outsourcing_showcase(env)
    seed_draft_result_files(env)
    seed_subcontractor_upload(env)
    seed_started_outside_accreditation(env)
    # Seeded results have no raw data file, and the planner books whichever machine is free, so the requirement comes
    # after every seed that sends a result.
    require_raw_data(env)
