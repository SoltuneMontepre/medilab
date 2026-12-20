"""Whether a way of testing gives numbers or descriptions, and the kinds of result a tester enters."""

NATURE_QUANTITATIVE = "quantitative"
NATURE_DESCRIPTIVE = "descriptive"
RESULT_NATURES = [
    (NATURE_QUANTITATIVE, "Quantitative"),
    (NATURE_DESCRIPTIVE, "Descriptive"),
]

KIND_MEASURED = "measured"
KIND_BELOW_LOQ = "below_loq"
KIND_NOT_DETECTED = "not_detected"
KIND_DESCRIPTIVE = "descriptive"
RESULT_KINDS = [
    (KIND_MEASURED, "Measured Value"),
    (KIND_BELOW_LOQ, "Below LOQ"),
    (KIND_NOT_DETECTED, "Not Detected"),
    (KIND_DESCRIPTIVE, "Descriptive"),
]
# The kinds of a quantitative way, whose printed text the system writes from the value or the detection limits.
QUANTITATIVE_KINDS = (KIND_MEASURED, KIND_BELOW_LOQ, KIND_NOT_DETECTED)
