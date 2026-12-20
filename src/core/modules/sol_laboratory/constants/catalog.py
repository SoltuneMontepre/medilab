# Context key set while a parameter saves its ways of testing and their sample types together: the parameter checks the
# default of each parameter and sample type once all of them are saved.
DEFAULTS_CHECKED_BY_PARAMETER = "medilab_defaults_checked_by_parameter"
# The value of that key: an object no RPC client can send, so a client cannot skip the check.
DEFAULTS_CHECKED = object()
# Context key set while a confirmed order creates its samples: the customer accepted their regulations, which the samples
# keep even when one is no longer in force.
REGULATIONS_ACCEPTED = "medilab_regulations_accepted"
# The value of that key: an object no RPC client can send, so a client cannot skip the check.
ACCEPTED = object()
# Context key set where a customer reads ways of testing, such as the cart and the quotation: a way is named by its
# parameter and method, never by the subcontractor that tests it.
WAY_BY_METHOD = "medilab_way_by_method"
# What a legal record of the laboratory is: an accreditation of ISO/IEC 17025, a registration of testing activities, a
# designation by a managing ministry, an eligibility for environmental monitoring, or another registration.
KIND_ACCREDITATION = "accreditation"
KIND_TESTING_REGISTRATION = "testing_registration"
KIND_DESIGNATION = "designation"
KIND_ENVIRONMENTAL_MONITORING = "environmental_monitoring"
KIND_OTHER = "other"
CERTIFICATE_KINDS = [
    (KIND_ACCREDITATION, "Accreditation"),
    (KIND_TESTING_REGISTRATION, "Testing activity registration"),
    (KIND_DESIGNATION, "Designation by a ministry"),
    (KIND_ENVIRONMENTAL_MONITORING, "Environmental monitoring eligibility"),
    (KIND_OTHER, "Other"),
]
# The kinds whose scope locks an in-house test outside it until the Lab Head unlocks it: testing outside them is not
# allowed. A designation or another registration only marks the report.
LOCKING_KINDS = (KIND_ACCREDITATION, KIND_TESTING_REGISTRATION, KIND_ENVIRONMENTAL_MONITORING)
