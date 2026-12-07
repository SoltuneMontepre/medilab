# The characters that separate the columns of a result file.
COMMA = "comma"
SEMICOLON = "semicolon"
TAB = "tab"
DELIMITERS = {COMMA: ",", SEMICOLON: ";", TAB: "\t"}
# The character before the decimals of a number in a result file.
DECIMAL_POINT = "point"
DECIMAL_COMMA = "comma"
# The extensions of the result files a value is read from.
READABLE_EXTENSIONS = frozenset({"csv", "txt"})
# The largest result file a value is read from, in bytes.
MAX_READ_SIZE = 5 * 1024 * 1024
# The encodings a result file is read in, in order: UTF-8, with or without its mark, then the Vietnamese Windows one.
ENCODINGS = ("utf-8-sig", "cp1258")
# Context key of a result sent from Medilab Mobile, which links no file, so its value is typed without raw data.
PHONE_SIGNING_CONTEXT = "test_result_signed_from_phone"
# Context key of the write that puts the value read from a linked file on a result.
READ_SOURCE_CONTEXT = "test_result_read_source"
