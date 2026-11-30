from typing import TYPE_CHECKING

from odoo import fields

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_LANG

if TYPE_CHECKING:
    _Base = fields.Field
else:
    _Base = object


class _WrittenForEveryReader(_Base):
    """A translated text the system writes in each language, such as a task named after its type, that a person
    writes once for every language: a plain value replaces every language, so no reader keeps an older text."""

    def write(self, records, value):
        if isinstance(value, str) and value:
            value = dict.fromkeys((code for code, _name in records.env[MODEL_RES_LANG].get_installed()), value)
        super().write(records, value)


class WrittenChar(_WrittenForEveryReader, fields.Char):
    pass


class WrittenText(_WrittenForEveryReader, fields.Text):
    pass
