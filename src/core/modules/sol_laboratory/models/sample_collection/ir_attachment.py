from collections import defaultdict
from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import OrderedSet

from odoo.addons.base.models.ir_attachment import SECURITY_FIELDS, condition_values
from odoo.addons.sol_laboratory.constants.laboratory_files import FILE_READ
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_IR_ATTACHMENT,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SIGNATURE,
)
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REQUEST_READER_GROUP
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_attachment as IrAttachmentBase
else:
    IrAttachmentBase = object


# Tệp Đính Kèm
class IrAttachment(models.Model, IrAttachmentBase):
    _name = MODEL_IR_ATTACHMENT
    _inherit = [MODEL_AUDIT_MIXIN, MODEL_IR_ATTACHMENT]
    # Where Odoo stores the file and the text it extracts from it, which say nothing the checksum does not.
    _audit_exclude = ("store_fname", "index_content")

    @api.model
    def _access_domain(self, operation):
        domain = super()._access_domain(operation)
        if self.env.su:
            return domain
        # A person's kept signature image is read only through their own profile page or mobile route, never as an
        # attachment, even by an administrator.
        domain &= ~(Domain("res_model", "=", MODEL_PERSON) & Domain("res_field", "=", "signature_attachment_id"))
        # Photos of a sample are shown wherever the customer's name for the sample is shown.
        reader = self.env.ref(TEST_REQUEST_READER_GROUP).id
        if self.env.is_system() or reader in self.env.user._get_group_ids():
            return domain
        return domain & Domain("res_model", "!=", MODEL_SAMPLE)

    @api.model
    def _upload_file(self, file, create_vals):
        # Staff who may not edit a sample still upload its photos from its form while they collect or receive it.
        if not self.env.su and create_vals.get("res_model") == MODEL_SAMPLE:
            sample = self.env[MODEL_SAMPLE].browse(create_vals.get("res_id")).exists()
            if sample and sample._can_attach_collection_photo():
                sample.check_access("read")
                return super(IrAttachment, self.sudo())._upload_file(file, create_vals).with_env(self.env)
        return super()._upload_file(file, create_vals)

    def _inaccessible_comodel_records(self, model_and_ids, operation):
        if self.env.su or MODEL_SIGNATURE not in model_and_ids:
            yield from super()._inaccessible_comodel_records(model_and_ids, operation)
            return
        other = {name: ids for name, ids in model_and_ids.items() if name != MODEL_SIGNATURE}
        if other:
            yield from super()._inaccessible_comodel_records(other, operation)
        signature_ids = OrderedSet(filter(None, model_and_ids.get(MODEL_SIGNATURE) or ()))
        for signature_id in self._inaccessible_signature_ids(signature_ids, operation):
            yield MODEL_SIGNATURE, signature_id

    def _inaccessible_signature_ids(self, signature_ids, operation):
        # A signature's image copy is never changed, and is read only with the document the signature belongs to.
        if not signature_ids:
            return ()
        if operation != "read":
            return signature_ids
        signatures = self.env[MODEL_SIGNATURE].sudo().browse(signature_ids).exists()
        by_model = defaultdict(set)
        for signature in signatures:
            if signature.document_model and signature.document_id:
                by_model[signature.document_model].add(signature.document_id)
        forbidden_docs = self._inaccessible_signature_documents(by_model)
        readable = {
            signature.id
            for signature in signatures
            if signature.document_model
            and signature.document_id
            and (signature.document_model, signature.document_id) not in forbidden_docs
        }
        return [signature_id for signature_id in signature_ids if signature_id not in readable]

    def _inaccessible_signature_documents(self, by_model):
        forbidden = set()
        version_ids = by_model.pop(MODEL_LABORATORY_FILE_VERSION, None)
        if version_ids:
            versions = self.env[MODEL_LABORATORY_FILE_VERSION].sudo().browse(version_ids)
            forbidden.update((MODEL_LABORATORY_FILE_VERSION, vid) for vid in version_ids - set(versions._ids))
            for version in versions:
                try:
                    version.file_id.with_env(self.env)._check_file_access(FILE_READ)
                except LaboratoryFileError:
                    forbidden.add((MODEL_LABORATORY_FILE_VERSION, version.id))
        if by_model:
            forbidden.update(super()._inaccessible_comodel_records(by_model, "read"))
        return forbidden

    def _search_res_access(self, operation, domain_operator):
        if domain_operator != "in":
            return super()._search_res_access(operation, domain_operator)
        domain = self.env.context.get("search_domain")
        if not isinstance(domain, Domain):
            domain = Domain.TRUE
        res_models = condition_values(self.sudo(False), "res_model", domain)
        if not res_models or MODEL_SIGNATURE not in res_models:
            return super()._search_res_access(operation, domain_operator)
        attachments = (
            self.sudo()
            .with_context(active_test=False)
            .search_fetch(domain & Domain("res_model", "=", MODEL_SIGNATURE), SECURITY_FIELDS)
            .sudo(False)
            ._filtered_access(operation)
        )
        signature_domain = Domain("id", "in", attachments.ids)
        if set(res_models) == {MODEL_SIGNATURE}:
            return signature_domain
        without_signatures = domain & Domain("res_model", "!=", MODEL_SIGNATURE)
        other_domain = super(IrAttachment, self.with_context(search_domain=without_signatures))._search_res_access(
            operation, domain_operator
        )
        return other_domain | signature_domain

    def _audit_scope(self):
        # Only the files of audited documents are recorded, not Odoo's own files, such as web assets or the stored
        # values of image fields.
        files = self.sudo().filtered(
            lambda file: bool(
                file.res_id
                and not file.res_field
                and file.res_model in self.env
                and self._audit_is_audited(file.res_model)
            )
        )
        return self.browse(files.ids)

    def _audit_parents(self):
        # A file's entries name the document it is attached to.
        return {file.id: (file.res_model, file.res_id) for file in self.sudo() if file.res_model and file.res_id}

    def write(self, vals):
        self._check_document_lock()
        return super().write(vals)

    def unlink(self):
        self._check_document_lock()
        return super().unlink()

    def _check_document_lock(self):
        """Refuse changing the files of a signed or issued document, such as its PDF; documents that lock their files
        say so with _files_locked()."""
        if self.env.su:
            return
        for model_name, attachments in self.sudo().grouped("res_model").items():
            if model_name not in self.env or not hasattr(self.env[model_name], "_files_locked"):
                continue
            if self.env[model_name].sudo().browse(attachments.mapped("res_id")).exists()._files_locked():
                raise UserError(self.env._("The files of a signed or issued document cannot be changed."))
