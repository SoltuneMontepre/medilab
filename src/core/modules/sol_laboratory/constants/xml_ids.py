"""External ids that Python code of the Laboratory module refers to."""

MODULE = "sol_laboratory"
ADMINISTRATOR_GROUP = "sol_laboratory.group_role_administrator"
ADMINISTRATOR_ROLE = "sol_laboratory.role_administrator"
ADMINISTRATOR_PERSON = "sol_laboratory.person_administrator"
AUDIT_READ_GROUP = "sol_laboratory.group_permission_audit_entry_read_all"
AUDIT_REPORT_ACTION = "sol_laboratory.action_report_audit"
# Only people who can read test requests see the customer and the customer's name for a sample.
TEST_REQUEST_READER_GROUP = "sol_laboratory.group_permission_test_request_read_all"
# Who reads machine bookings, and so their machines, testers and times in plan revisions.
BOOKING_READER_GROUPS = (
    "sol_laboratory.group_permission_machine_booking_read_all,"
    "sol_laboratory.group_permission_machine_booking_read_own_department"
)
# Who sees what a machine is doing now: the readers of bookings and the testers who run them.
MACHINE_LIVE_GROUPS = f"{BOOKING_READER_GROUPS},sol_laboratory.group_permission_test_result_create_all"
# Only people who can read results see the results a test report prints.
TEST_RESULT_READER_GROUP = "sol_laboratory.group_permission_test_result_read_all"
# Only people who manage dispatches see the report a subcontractor returned; sample delivery staff, who may read every
# dispatch to carry it, do not.
DISPATCH_MANAGER_GROUP = "sol_laboratory.group_permission_subcontract_dispatch_edit_all"
# Only people who can read test reports see the reports of a test request.
TEST_REPORT_READER_GROUP = "sol_laboratory.group_permission_test_report_read_all"
# Only people who can read handover records see what a sample's handovers listed.
OTHER_PACKAGING_TYPE = "sol_laboratory.packaging_type_other"
EXPECTED_SAMPLING_READER_GROUP = "sol_laboratory.group_permission_expected_sampling_read_all"
HANDOVER_RECORD_SAMPLE_READER_GROUP = "sol_laboratory.group_permission_handover_record_sample_read_all"
# Only people who can read sample returns see what was returned to the customer, and to whom.
SAMPLE_RETURN_READER_GROUP = "sol_laboratory.group_permission_sample_return_read_all"
# Only people who can read sample portions, of every department or of their own, see the portions a sample is split into.
SAMPLE_PORTION_READER_GROUPS = (
    "sol_laboratory.group_permission_sample_portion_read_all,"
    "sol_laboratory.group_permission_sample_portion_read_own_department"
)
# The laboratory files permission: its holders sign computers in and work in the folders they are members of.
LABORATORY_FILES_GROUP = "sol_laboratory.group_permission_laboratory_folder_create_all"
# Folder administration: every folder, its owner, members and rules, turning it off and archiving it.
FOLDER_ADMINISTRATION_GROUP = "sol_laboratory.group_permission_laboratory_folder_edit_all"
# Only people who maintain customers read a customer's citizen ID.
CUSTOMER_EDITOR_GROUP = "sol_laboratory.group_permission_customer_edit_all"
# People who assign the tasks of every department also claim the testing tasks of every department.
TASK_EDITOR_GROUP = "sol_laboratory.group_permission_task_edit_all"
TASK_EDITOR_GROUPS = (
    "sol_laboratory.group_permission_task_edit_all",
    "sol_laboratory.group_permission_task_edit_any_department",
)
# People who edit the bookings of every department, the Lab Head, decide the moves testers ask for.
BOOKING_EDITOR_ALL_GROUP = "sol_laboratory.group_permission_machine_booking_edit_all"
SAMPLE_LABEL_REPORT = "sol_laboratory.action_report_sample_label"
HANDOVER_RECORD_REPORT = "sol_laboratory.action_report_handover_record"
SUBCONTRACT_DISPATCH_REPORT = "sol_laboratory.action_report_subcontract_dispatch"
TEST_REPORT_REPORT = "sol_laboratory.action_report_test_report"
# The folders of the DOCX files of report templates and of report drafts, which only their documents give access to.
REPORT_TEMPLATES_FOLDER = "sol_laboratory.laboratory_folder_report_templates"
REPORT_DRAFTS_FOLDER = "sol_laboratory.laboratory_folder_report_drafts"
DEPARTMENTS_MENU = "hr.menu_hr_department_kanban"
# The wizard handing the samples selected on the web over to a department.
DEPARTMENT_HANDOVER_ACTION = "sol_laboratory.action_medilab_department_handover"
# The lists the overview counts and opens.
SAMPLE_ACTION = "sol_laboratory.action_medilab_sample"
SAMPLE_HANDOVER_ACTION = "sol_laboratory.action_medilab_sample_handover"
SAMPLE_TEST_ACTION = "sol_laboratory.action_medilab_sample_test"
TASK_REASSIGN_ACTION = "sol_laboratory.action_medilab_task_reassign"
TEST_REQUEST_ACTION = "sol_laboratory.action_medilab_test_request"
TEST_RESULT_ACTION = "sol_laboratory.action_medilab_test_result"
