from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.laboratory_files import FILE_READ
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_FILE, MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_laboratory_file as LaboratoryFileResultBase
else:
    LaboratoryFileResultBase = object


# Tệp Phòng Thí Nghiệm: a file of the file browser on a result's form, linked to the result there.
class LaboratoryFileResult(models.Model, LaboratoryFileResultBase):
    _inherit = MODEL_LABORATORY_FILE

    def action_link_to_result(self):
        """Link the file's current version to the result of the context's test_result_id."""
        self.ensure_one()
        result = self.env[MODEL_TEST_RESULT].browse(self.env.context.get("test_result_id")).exists()
        if not result:
            raise UserError(self.env._("Save the result before linking a file."))
        self._check_file_access(FILE_READ)
        result._link_file_version(self.sudo().current_version_id)
