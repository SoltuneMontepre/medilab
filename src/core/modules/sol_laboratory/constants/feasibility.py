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

# What exactly keeps a way from being performed now, within its reason group.
# It does not apply to the sample type.
CAUSE_NOT_APPLICABLE = "not_applicable"
# Nobody of its department is authorized for its parameter.
CAUSE_NOBODY_AUTHORIZED = "nobody_authorized"
# Its method has no machine and the way has no duration, so no test of it can be timed.
CAUSE_NO_DURATION = "no_duration"
# Its method has machines and none is in use with a valid calibration.
CAUSE_NO_USABLE_MACHINE = "no_usable_machine"
# Its subcontractor is archived or its accreditation has expired.
CAUSE_SUBCONTRACTOR = "subcontractor"
# The causes the laboratory's head of department resolves in the way's setup, so the way is not offered while one holds.
SETUP_CAUSES = (CAUSE_NOBODY_AUTHORIZED, CAUSE_NO_DURATION)

# The reasons of Can be performed, the first that applies given first.
PERFORM_REASONS = (REASON_NO_EQUIPMENT, REASON_CANNOT_PERFORM_YET, REASON_SUBCONTRACTOR_UNAVAILABLE)
# The reasons an order is not yet assessable, the first that applies given first.
UNKNOWN_REASONS = (REASON_ORDER_INCOMPLETE, REASON_LAB_DATA_INCOMPLETE, REASON_OVERRUN_UNESTIMATED)

# What accepting a priority request does to the laboratory's work, from the simulation of the order as urgent work.
# Fits without moving any work the laboratory holds: Sales decides alone.
IMPACT_NONE = "no_impact"
# Moves work of other orders that has no reserved slot yet, which all still finishes by its internal due date.
IMPACT_SAFE = "safe_displacement"
# Moves a scheduled booking, or leaves other work finishing after its internal due date.
IMPACT_RISK = "commitment_or_deadline_risk"
# No arrangement finishes the order by the requested date.
IMPACT_INFEASIBLE = "infeasible"
# The impacts from the least to the most disruptive.
IMPACTS = (IMPACT_NONE, IMPACT_SAFE, IMPACT_RISK, IMPACT_INFEASIBLE)
