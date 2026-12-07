"""A printed report opened read-only in ONLYOFFICE's viewer in a new tab; where ONLYOFFICE is not set up or does not
answer, the browser's own viewer shows the report."""

import json
import time

from odoo.http import request
from odoo.tools.safe_eval import safe_eval

from odoo.addons.sol_laboratory.constants.laboratory_editing import EDITING_UNAVAILABLE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_HTTP,
    MODEL_LABORATORY_CONTENT,
    MODEL_LABORATORY_EDITING_SESSION,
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


def viewer_action(report, record):
    """The action that opens the report of the record in the viewer, in a new tab."""
    return {"type": "ir.actions.act_url", "url": viewer_path(report, record), "target": "new"}


def report_title(report, record):
    """The file name Odoo downloads the report of the record under."""
    name = safe_eval(report.print_report_name, {"object": record, "time": time}) if report.print_report_name else ""
    return f"{name or report.name}.pdf"


def viewer_config(env, content, title, ui_theme):
    """The viewer configuration of the stored PDF: the viewing service reads it from a presigned address of its content,
    never through Odoo, and the configuration is signed for as long as that address lasts. Nothing is edited, saved or
    downloaded from the viewer: a download is Odoo's, where the audit trail records it."""
    content = content.sudo()
    seconds = env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("laboratory_file_url_minutes") * 60
    config = {
        "document": {
            "fileType": "pdf",
            "key": content.sha256,
            "title": title,
            "url": laboratory_bucket.read_address(content.object_key, seconds, title),
            "permissions": {"edit": False, "download": False, "comment": False},
        },
        "documentType": "pdf",
        "editorConfig": {
            "mode": "view",
            "lang": (env.user.lang or "en_US").split("_")[0],
            "user": {"id": str(env.user.id), "name": env.user.name},
            "customization": {"uiTheme": ui_theme},
        },
    }
    return {**config, "token": sign(config, jwt_secret(), seconds)}


def view_pdf(pdf, title, retry_path, fallback_url):
    """The page that shows the PDF in ONLYOFFICE's viewer, or a redirect to fallback_url, which shows it in the browser,
    while ONLYOFFICE or the laboratory files storage is unavailable."""
    env = request_env()
    try:
        env[MODEL_LABORATORY_EDITING_SESSION]._check_editing_available()
        public, _callback, bucket_origin = editor_origins()
        content = env[MODEL_LABORATORY_CONTENT].sudo()._store_bytes(pdf)
        ui_theme = "theme-dark" if env[MODEL_IR_HTTP].color_scheme() == "dark" else "theme-light"
        config = viewer_config(env, content, title, ui_theme)
    except LaboratoryFileError as error:
        if error.code != EDITING_UNAVAILABLE:
            raise
        return request.redirect(fallback_url)
    except (ValueError, laboratory_bucket.BucketUnavailable):
        return request.redirect(fallback_url)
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
