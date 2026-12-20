from pathlib import Path

from lxml import etree

from odoo import api
from odoo.api import SUPERUSER_ID

DATA = Path(__file__).resolve().parents[2] / "data" / "sol_laboratory"
# The catalog files whose records hold a unique key, with the fields of the key.
UNIQUE_KEYS = {
    "measurement_unit.xml": ("name",),
    "testing_method.xml": ("code",),
    "testing_method_step.xml": ("method_id", "sequence"),
    "chemical.xml": ("code",),
    "parameter_method_sample_type.xml": ("parameter_method_id", "sample_type_id"),
}


def migrate(cr, _version):
    # The laboratory's upgrade dropped the result file formats and their columns. Odoo never deletes the external ids
    # of demo records that load without updates, so those of the demo AAS format and its lead column go here.
    cr.execute(
        """
        DELETE FROM ir_model_data
         WHERE module = 'sol_demo' AND model IN ('medilab.result.file.format', 'medilab.result.file.column')
        """
    )
    # The sourced catalog adds records, such as TCVN 9333:2012, its chemicals and the steps of every method, whose key a
    # record made by hand may already hold; that record gets the XML id, so loading the files does not create a second.
    env = api.Environment(cr, SUPERUSER_ID, {})
    for name, keys in UNIQUE_KEYS.items():
        for record in etree.parse(DATA / name).iter("record"):
            _adopt(env, record, keys)


def _adopt(env, record, keys):
    data = env["ir.model.data"]
    xml_id = record.get("id")
    if data.search_count([("module", "=", "sol_demo"), ("name", "=", xml_id)]):
        return
    model = env[record.get("model")].with_context(active_test=False)
    domain = _key_domain(env, model, record, keys)
    if domain is None:
        return
    existing = model.search(domain, limit=1)
    if existing:
        data.create(
            {"module": "sol_demo", "name": xml_id, "model": model._name, "res_id": existing.id, "noupdate": True}
        )


def _key_domain(env, model, record, keys):
    """The domain that finds the record holding the XML record's key; None when a key field is missing or unresolved."""
    domain = []
    for key in keys:
        node = record.find(f"field[@name='{key}']")
        if node is None:
            return None
        if ref := node.get("ref"):
            target = env.ref(ref if "." in ref else f"sol_demo.{ref}", raise_if_not_found=False)
            if not target:
                return None
            domain.append((key, "=", target.id))
        else:
            value = node.text or ""
            domain.append((key, "=", int(value) if model._fields[key].type == "integer" else value))
    return domain
