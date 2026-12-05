import logging

from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

_logger = logging.getLogger(__name__)

# Records whose Vietnamese changed: the package page no longer offers adding a parameter.
CHANGED = [("ir.ui.view", "catalog_package_page")]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
    # A package no regulation in force limits wholly is not sold until the administrator gives it one.
    cr.execute("SELECT code FROM medilab_service_package WHERE regulation_id IS NULL ORDER BY code")
    codes = [code for (code,) in cr.fetchall()]
    if codes:
        _logger.warning(
            "These service packages follow no regulation and are not sold until one is chosen: %s", ", ".join(codes)
        )
