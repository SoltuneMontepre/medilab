"""Triggers, actions and statuses of tasks."""

MANUAL_TRIGGER = "manual"
SAMPLE_RECEIVED_TRIGGER = "sample_received"
RETENTION_DUE_TRIGGER = "retention_due"
REPORT_DRAFTED_TRIGGER = "report_drafted"
# Issuing a report gives Sales a task to start its delivery; starting a postal delivery gives sample delivery staff a
# posting task.
REPORT_ISSUED_TRIGGER = "report_issued"
REPORT_POST_TRIGGER = "report_post_started"
START_DELIVERY_ACTION = "start_delivery"
POST_ACTION = "post"
# The ways Sales starts the delivery of an issued report: the request's other way is agreed as one of them.
START_DELIVERY_METHODS = ("email", "in_person", "post")
SAMPLE_COLLECTION_CODE = "sample_collection"
SAMPLE_TEST_CODE = "sample_test"
SAMPLE_RETENTION_CODE = "sample_retention"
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
