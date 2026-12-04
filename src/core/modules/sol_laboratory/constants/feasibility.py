"""The answers of an order's feasibility check and the groups of reasons Sales sees when an answer is not yes."""

ANSWER_YES = "yes"
ANSWER_NO = "no"
ANSWER_UNKNOWN = "unknown"

# Can be performed: a way's method needs a machine and none is linked, in use and calibrated.
REASON_NO_EQUIPMENT = "no_equipment"
# Can be performed: a way has no authorized person in its department, no duration without a machine, or does not apply
# to the sample type.
REASON_CANNOT_PERFORM_YET = "cannot_perform_yet"
# Can be performed: a way's subcontractor is archived or its accreditation has expired.
REASON_SUBCONTRACTOR_UNAVAILABLE = "subcontractor_unavailable"
# In time: the laboratory cannot finish before the date it answers for.
REASON_NOT_BEFORE_DATE = "not_before_date"
# In time: the date it answers for has passed.
REASON_DATE_PASSED = "date_passed"
# Not yet assessable: a line without a sample type or a way, or no pickup day.
REASON_ORDER_INCOMPLETE = "order_incomplete"
# Not yet assessable: a way without a standard turnaround.
REASON_LAB_DATA_INCOMPLETE = "lab_data_incomplete"
# Not yet assessable: a measurement past its end holds a machine a test needs, and no estimate of when it ends is
# approved.
REASON_OVERRUN_UNESTIMATED = "overrun_unestimated"

# The reasons of Can be performed, the first that applies given first.
PERFORM_REASONS = (REASON_NO_EQUIPMENT, REASON_CANNOT_PERFORM_YET, REASON_SUBCONTRACTOR_UNAVAILABLE)
# The reasons an order is not yet assessable, the first that applies given first.
UNKNOWN_REASONS = (REASON_ORDER_INCOMPLETE, REASON_LAB_DATA_INCOMPLETE, REASON_OVERRUN_UNESTIMATED)
