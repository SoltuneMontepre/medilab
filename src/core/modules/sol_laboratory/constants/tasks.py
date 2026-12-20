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
APPROVE_ACTION = "approve"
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
# Why an administrator reviews a task that names a document: changed after it was created, created before the trail
# recorded it or with its entries archived, or naming a document or action its type does not.
LINK_CHANGED = "changed_after_creation"
LINK_UNRECORDED = "creation_not_recorded"
LINK_NOT_OF_TYPE = "not_of_its_type"
