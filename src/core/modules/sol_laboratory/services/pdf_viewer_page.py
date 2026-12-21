"""A printed report or a laboratory file opened read-only in ONLYOFFICE's viewer in a new tab; where ONLYOFFICE is not
set up or does not answer, the browser shows the report or takes the file from its own address."""

import json
import posixpath

from werkzeug.exceptions import NotFound

from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools.safe_eval import safe_eval, time

from odoo.addons.sol_laboratory.constants.laboratory_editing import EDITING_UNAVAILABLE, VIEWED_DOCUMENT_TYPES
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_HTTP,
    MODEL_LABORATORY_CONTENT,
    MODEL_LABORATORY_EDITING_SESSION,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FOLDER,
    MODEL_RES_CONFIG_SETTINGS,
)
from odoo.addons.sol_laboratory.services import laboratory_bucket
from odoo.addons.sol_laboratory.services.laboratory_editor_page import (
    ASSETS,
    asset_version,
    editor_origins,
    page_headers,
)
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.onlyoffice_jwt import jwt_secret, sign
from odoo.addons.sol_laboratory.services.request_env import request_env


def viewer_path(report, record):
    return f"/medilab/pdf-viewer/reports/{report.id}/{record.id}"


def file_viewer_path(file_id):
    return f"/medilab/laboratory-files/{file_id}/view"


def viewer_action(report, record):
    """The action that opens the report of the record in the viewer, in a new tab."""
    return {"type": "ir.actions.act_url", "url": viewer_path(report, record), "target": "new"}


def report_title(report, record):
    """The file name Odoo downloads the report of the record under."""
    name = safe_eval(report.print_report_name, {"object": record, "time": time}) if report.print_report_name else ""
    return f"{name or report.name}.pdf"


def _address_seconds(env):
    return env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("laboratory_file_url_minutes") * 60


def viewer_config(env, sha256, address, title, ui_theme):
    """The viewer configuration of stored content: the viewing service reads it from its presigned address, never
    through Odoo, and the configuration is signed for as long as that address lasts. Nothing is edited, saved or
    downloaded from the viewer: a download is Odoo's, where the audit trail records it."""
    extension = posixpath.splitext(title)[1].removeprefix(".").lower()
    config = {
        "document": {
            "fileType": extension,
            "key": sha256,
            "title": title,
            "url": address,
            "permissions": {"edit": False, "download": False, "comment": False},
        },
        "documentType": VIEWED_DOCUMENT_TYPES[extension],
        "editorConfig": {
            "mode": "view",
            "lang": (env.user.lang or "en_US").split("_")[0],
            "user": {"id": str(env.user.id), "name": env.user.name},
            "customization": {"uiTheme": ui_theme},
        },
    }
    return {**config, "token": sign(config, jwt_secret(), _address_seconds(env))}


def _viewer_page(env, stored, title, retry_path, fallback_url, local=True):
    """The page that shows the content stored() gives, as its SHA-256 and presigned address, in ONLYOFFICE's viewer,
    or a redirect to fallback_url while ONLYOFFICE or the laboratory files storage is unavailable."""
    try:
        env[MODEL_LABORATORY_EDITING_SESSION]._check_editing_available()
        public, _callback, bucket_origin = editor_origins()
        sha256, address = stored()
        ui_theme = "theme-dark" if env[MODEL_IR_HTTP].color_scheme() == "dark" else "theme-light"
        config = viewer_config(env, sha256, address, title, ui_theme)
    except LaboratoryFileError as error:
        if error.code != EDITING_UNAVAILABLE:
            raise
        return request.redirect(fallback_url, local=local)
    except (ValueError, laboratory_bucket.BucketUnavailable):
        return request.redirect(fallback_url, local=local)
    script_url = public + "/web-apps/apps/api/documents/api.js"
    response = request.render(
        "sol_laboratory.pdf_viewer_page",
        {
            "config_json": json.dumps(config, ensure_ascii=True),
            "title": title,
            "retry_path": retry_path,
            "script_url": script_url,
            "public_origin": public,
            "assets": ASSETS,
            "asset_version": asset_version(),
            "language": (env.lang or "en_US").replace("_", "-"),
        },
    )
    response.flatten()
    return page_headers(response, public, bucket_origin)


def view_pdf(pdf, title, retry_path, fallback_url):
    """The page that shows the PDF in ONLYOFFICE's viewer, or a redirect to fallback_url, which shows it in the
    browser."""
    env = request_env()

    def stored():
        content = env[MODEL_LABORATORY_CONTENT].sudo()._store_bytes(pdf).sudo()
        return content.sha256, laboratory_bucket.read_address(content.object_key, _address_seconds(env), title)

    return _viewer_page(env, stored, title, retry_path, fallback_url)


def view_file(file_id):
    """The page that shows the current version of a laboratory file the person may read in ONLYOFFICE's viewer, or a
    redirect to the version's presigned address. Either way the audit trail records the download. A file that is
    missing, not the person's to read or not shown in the viewer is the same 404."""
    env = request_env()
    file = env[MODEL_LABORATORY_FILE].browse(file_id)
    try:
        if not (0 < file_id < 2**31 and file.sudo().exists() and file._is_viewed_online()):
            raise NotFound()
        # Report templates and drafts are read with the permissions of their template or report.
        if not file._is_report_document():
            env[MODEL_LABORATORY_FOLDER]._check_laboratory_files_permission()
        version = file.sudo().current_version_id
        address, _expires_at = file._download_address(version)
    except (LaboratoryFileError, UserError):
        raise NotFound() from None
    title = posixpath.basename(file.sudo().path or "")
    return _viewer_page(env, lambda: (version.sha256, address), title, file_viewer_path(file_id), address, local=False)
