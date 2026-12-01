import hmac
import posixpath
from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.laboratory_editing import (
    CALLBACK_CLOSED_UNCHANGED,
    CALLBACK_EDITING,
    CALLBACK_FORCE_SAVE_FAILED,
    CALLBACK_FORCE_SAVED,
    CALLBACK_READY_TO_SAVE,
    CALLBACK_SAVE_FAILED,
    EDITING_UNAVAILABLE,
    SAVED_STATUSES,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_CONTENT,
    MODEL_LABORATORY_EDITING_SESSION,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_RES_USERS,
)
from odoo.addons.sol_laboratory.services import laboratory_bucket, office_parts
from odoo.addons.sol_laboratory.services.editing_callback_logging import record_staged_document
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_up
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.onlyoffice_jwt import EditingCallbackRefused, jwt_secret, sign, verify_callback
from odoo.addons.sol_laboratory.services.saved_documents import (
    SavedDocumentRefused,
    SavedDocumentTooLarge,
    SavedDocumentUnavailable,
    saved_document,
)
from odoo.addons.sol_laboratory.services.type_values import value_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_laboratory_editing_session as LaboratoryEditingSessionBase
else:
    LaboratoryEditingSessionBase = object

# The editor of each Office extension.
DOCUMENT_TYPES = {"docx": "word", "xlsx": "cell", "pptx": "slide"}
# Statuses that are only activity: someone is editing, or the editing service could not make a save while editing.
ACTIVITY_STATUSES = (CALLBACK_EDITING, CALLBACK_FORCE_SAVE_FAILED)


# Phiên Chỉnh Sửa Trực Tuyến
class LaboratoryEditingSession(models.Model, LaboratoryEditingSessionBase):
    _inherit = MODEL_LABORATORY_EDITING_SESSION

    @api.model
    def _check_editing_available(self):
        """Refuse with editing_unavailable while the editing service has no secret or does not answer its health
        check."""
        if not jwt_secret() or not is_editing_service_up():
            raise LaboratoryFileError(
                EDITING_UNAVAILABLE,
                self.env._("Online editing is unavailable right now. Syncing, history and restoring still work."),
            )

    def _editor_config(self, user, callback_url, ui_theme="theme-light"):
        """The editor configuration of the session for the user: the editing service reads the base version from a
        presigned address of its content, never through Odoo, and calls back on callback_url. It is signed for as long
        as that address lasts, the file address lifetime of the settings. Force save is on, so saving in the editor
        stores a version at once, and the editor shows the interface theme."""
        self.ensure_one()
        secret = jwt_secret()
        if not secret:
            raise LaboratoryFileError(EDITING_UNAVAILABLE, self.env._("Online editing is unavailable right now."))
        session = self.sudo()
        lifetime_seconds = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("laboratory_file_url_minutes") * 60
        document_url = session.base_version_id._read_address(lifetime_seconds)
        path = session.file_id.path
        assert path is not False
        extension = posixpath.splitext(path)[1].removeprefix(".").lower()
        config = {
            "document": {
                "fileType": extension,
                "key": session.document_key,
                "title": posixpath.basename(path),
                "url": document_url,
                "permissions": {"edit": True},
            },
            "documentType": DOCUMENT_TYPES[extension],
            "editorConfig": {
                "callbackUrl": callback_url,
                "mode": "edit",
                "lang": (user.lang or "en_US").split("_")[0],
                "user": {"id": str(user.id), "name": user.name},
                "customization": {"forcesave": True, "uiTheme": ui_theme},
            },
        }
        return {**config, "token": sign(config, secret, lifetime_seconds)}

    @api.model
    def _from_callback(self, callback_token, body, header):
        """The session the editing service calls back for and the fields of its call, once its tokens, its callback
        token and its document key are checked. Raises EditingCallbackRefused otherwise."""
        fields = verify_callback(body, header, jwt_secret())
        session = self._from_callback_token(callback_token)
        key = fields.get("key")
        if not session or not isinstance(key, str):
            raise EditingCallbackRefused("The callback is for no editing session.")
        try:
            key_bytes = key.encode()
        except UnicodeEncodeError:
            raise EditingCallbackRefused("The callback's document key is not valid UTF-8.") from None
        if not hmac.compare_digest(value_as(session.document_key, str).encode(), key_bytes):
            raise EditingCallbackRefused("The callback's document key is not its session's.")
        return session, fields

    def _receive_callback(self, fields):
        """Act on a checked call of the editing service. True when it is answered with success; false when it is
        answered with an error so it calls back again, which must not roll back what this did. A status the editing
        service never sends is refused."""
        self.ensure_one()
        status = fields.get("status")
        # A JSON true is not a status, though Python takes it for 1.
        if type(status) is not int:
            raise EditingCallbackRefused("The callback has no status.")
        if status in ACTIVITY_STATUSES:
            self._touch()
            return True
        if status in (CALLBACK_READY_TO_SAVE, CALLBACK_FORCE_SAVED):
            return self._receive_save(fields, final=status == CALLBACK_READY_TO_SAVE)
        if status == CALLBACK_SAVE_FAILED:
            self._fail(self.env._("The editing service could not save the document."))
            return True
        if status == CALLBACK_CLOSED_UNCHANGED:
            self._close_unchanged()
            return True
        raise EditingCallbackRefused(f"The callback's status {status} is not one the editing service sends.")

    def _receive_save(self, fields, final):
        """Fetch the saved document and store it as a save of the session: the final one once everyone has left, or
        one made while people edit, which leaves the session open unless the document is over the limit. A session a
        save has already ended fetches nothing, as this is the editing service repeating a call it got no answer to."""
        self.ensure_one()
        if self.sudo().status in SAVED_STATUSES:
            return True
        editor, editors = self._editors_of(fields)
        try:
            with saved_document(fields.get("url")) as chunks:
                content = self._store_saved_document(chunks)
        except SavedDocumentRefused as error:
            raise EditingCallbackRefused(str(error)) from None
        except SavedDocumentTooLarge:
            self._fail(self.env._("The saved document is over 5 GiB, the largest file kept."))
            return True
        except SavedDocumentUnavailable:
            if final:
                self._keep_saving()
            else:
                self._touch()
            return False
        if not editor:
            reason = self.env._(
                "The editing service named nobody who can save the file; the saved content is kept under %s.",
                content.object_key,
            )
            if final:
                self._fail(reason)
            else:
                self.sudo()._audit("edit", reason)
            return final
        version = self._store_save(content=content, editor=editor, editors=editors, final=final)
        return final or bool(version)

    def _store_saved_document(self, chunks):
        """Write the chunks of a saved document to a new object, computing its size and SHA-256 on the way, and return
        the verified content _store_save() takes: the new content, or the content already stored with that SHA-256.
        A document with the parts of the session's last save, which is still the file's current version, is the content
        of that save, as the editing service writes it again with new ZIP timestamps once everyone has left. While the
        bucket cannot be reached nothing is stored, and the save waits for the editing service to call back again.

        When Odoo runs the request again, the document is written again to another object; the first has no content
        that counts, and reconciliation deletes it."""
        content = self.env[MODEL_LABORATORY_CONTENT].sudo()._new_pending()
        try:
            size, sha256 = laboratory_bucket.write(content.object_key, chunks)
        except laboratory_bucket.BucketUnavailable as error:
            content._fail()
            raise SavedDocumentUnavailable(str(error)) from error
        except (SavedDocumentTooLarge, SavedDocumentUnavailable):
            content._fail()
            raise
        record_staged_document(self.id, content.object_key, sha256, size)
        session = self.sudo()
        last = session.committed_version_id
        if (
            last
            and last == session.file_id.current_version_id
            and last.size == size
            and last.sha256 != sha256
            and office_parts.same_parts(content.object_key, last.content_id.object_key)
        ):
            content._fail()
            return last.content_id
        return content._settle(sha256, size)

    def _editors_of(self, fields):
        """The person who saved, the last one the editing service names, and everyone who changed the document. The
        ids are those of the editor configuration; an id of no active user is left out."""
        users = fields.get("users")
        users = users if isinstance(users, list) else []
        history = fields.get("history")
        changes = history.get("changes") if isinstance(history, dict) else None
        changes = changes if isinstance(changes, list) else []
        changed_by = [
            change["user"].get("id")
            for change in changes
            if isinstance(change, dict) and isinstance(change.get("user"), dict)
        ]
        editor = self._user_of(users[-1] if users else None)
        editors = self.env[MODEL_RES_USERS].sudo().browse()
        for user_id in changed_by:
            editors |= self._user_of(user_id)
        return editor, editors | editor

    def _user_of(self, user_id):
        users = self.env[MODEL_RES_USERS].sudo()
        if not isinstance(user_id, str) or not (user_id.isascii() and user_id.isdigit()):
            return users.browse()
        return users.search([("id", "=", int(user_id))], limit=1)
