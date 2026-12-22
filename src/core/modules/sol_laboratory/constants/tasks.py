"""Triggers, actions and statuses of tasks."""

MANUAL_TRIGGER = "manual"
SAMPLE_RECEIVED_TRIGGER = "sample_received"
RETENTION_DUE_TRIGGER = "retention_due"
REPORT_DRAFTED_TRIGGER = "report_drafted"
# Issuing a report gives Sales a task to start its delivery; starting a postal delivery gives sample delivery staff a
# posting task.
REPORT_ISSUED_TRIGGER = "report_issued"
REPORT_POST_TRIGGER = "report_post_started"
DISPATCH_DRAFTED_TRIGGER = "dispatch_drafted"
# A subcontractor's result sent for approval gives the head of the department that tests the way a task to approve it.
OUTSOURCED_RESULT_TRIGGER = "outsourced_result_sent"
# A result tested in the laboratory sent for approval gives the head of the department that tested it a task to approve
# it.
RESULT_SENT_TRIGGER = "result_sent"
# A change request waiting for its approval chain gives the role of the level that signs it next a task to sign it.
CHANGE_REQUEST_APPROVAL_TRIGGER = "change_request_approval_requested"
APPROVE_ACTION = "approve"
# The action of a task that signs its document, such as a report or a change request.
SIGNING_ACTION = "sign"
START_DELIVERY_ACTION = "start_delivery"
POST_ACTION = "post"
CARRY_ACTION = "carry"
# Task types that follow the sample delivery staff role named in the Laboratory settings.
SAMPLE_DELIVERY_TASK_TYPES = (
    "sol_laboratory.task_type_subcontract_dispatch",
    "sol_laboratory.task_type_sample_reception",
)
# The ways Sales starts the delivery of an issued report: the request's other way is agreed as one of them.
START_DELIVERY_METHODS = ("email", "in_person", "post")
SAMPLE_COLLECTION_CODE = "sample_collection"
SAMPLE_RECEPTION_CODE = "sample_reception"
SAMPLE_RECEPTION_TRIGGER = "counter_reception_expected"
SAMPLE_RECEPTION_ACTION = "receive_counter"
SAMPLE_TEST_CODE = "sample_test"
SAMPLE_RETENTION_CODE = "sample_retention"
# An archived laboratory folder flagged after its retention date gives the administrators a task to review the removal
# of its content.
FOLDER_RETENTION_TRIGGER = "folder_retention_due"
RETENTION_REVIEW_ACTION = "review_retention"
# Receiving a test request's samples gives the person who received them a task to hand them over to their departments;
# handing a sample over gives the department a task to record its receipt.
SAMPLES_STORED_TRIGGER = "samples_stored"
SAMPLE_HANDED_OVER_TRIGGER = "sample_handed_over"
DEPARTMENT_HANDOVER_CODE = "department_handover"
DEPARTMENT_RECEIPT_CODE = "department_receipt"
HAND_OVER_ACTION = "hand_over"
RECEIVE_ACTION = "receive"
FINAL_STATUSES = ("done", "cancelled")
# Sales asking a department to complete the setup of a way of testing an order needs, such as its duration or who may
# test it; the system closes the task once the way can be performed.
WAY_SETUP_TRIGGER = "way_setup_asked"
WAY_SETUP_ACTION = "complete_setup"
# The action of the testing task a received sample creates for each of its tests.
TESTING_ACTION = "test"
# A tester asking to move their reserved booking gives the Lab Head a task to approve or refuse the move.
MOVE_REQUESTED_TRIGGER = "booking_move_requested"
DECIDE_MOVE_ACTION = "decide_move"
# A tester reporting when a measurement past its end finishes gives the head of its department a task to review it.
OVERRUN_REPORTED_TRIGGER = "booking_overrun_reported"
REVIEW_OVERRUN_ACTION = "review_overrun"
# A machine failure ending a measurement gives the head of its department a task to assess the interrupted result.
RESULT_INTERRUPTED_TRIGGER = "result_interrupted"
ASSESS_INTERRUPTION_ACTION = "assess_interruption"
# A sample put on hold insufficient, or whose delivery to a subcontractor failed, gives the head of each department
# testing it a task to ask for it to be collected again.
RECOLLECTION_NEEDED_TRIGGER = "recollection_needed"
REQUEST_RECOLLECTION_ACTION = "request_recollection"
# Why an administrator reviews a task that names a document: changed after it was created, created before the trail
# recorded it or with its entries archived, or naming a document or action its type does not.
LINK_CHANGED = "changed_after_creation"
LINK_UNRECORDED = "creation_not_recorded"
LINK_NOT_OF_TYPE = "not_of_its_type"
