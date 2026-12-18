from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_REGULATION
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# The legal document and official text of each demo regulation, and the regulation that replaces it.
REGULATIONS = {
    "sol_demo.demo_regulation_qcvn_6_1": {
        "issuing_document": "Circular 34/2010/TT-BYT",
        "official_url": "https://congbao.chinhphu.vn/noi-dung-van-ban-so-34-2010-tt-byt-2350",
    },
    "sol_demo.demo_regulation_qcvn_8_2": {
        "issuing_document": "Circular 02/2011/TT-BYT",
        "official_url": "https://congbao.chinhphu.vn/noi-dung-van-ban-so-02-2011-tt-byt-12366",
    },
    "sol_demo.demo_regulation_qcvn_01_1": {
        "issuing_document": "Circular 41/2018/TT-BYT",
        "official_url": "https://congbao.chinhphu.vn/noi-dung-van-ban-so-41-2018-tt-byt-27933?cbid=24939",
    },
    "sol_demo.demo_regulation_qcvn_08": {
        "issuing_document": "Circular 01/2023/TT-BTNMT",
        "official_url": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/3/01-btnmt-qc08.pdf",
    },
    "sol_demo.demo_regulation_qcvn_01_2009": {"issuing_document": "Circular 04/2009/TT-BYT"},
}
REPLACED = {"sol_demo.demo_regulation_qcvn_01_2009": "sol_demo.demo_regulation_qcvn_01_1"}


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    model = env[MODEL_REGULATION].with_context(active_test=False)
    for xml_id, values in REGULATIONS.items():
        regulation = reference_as(model, xml_id, raise_if_not_found=False)
        if regulation:
            regulation.write({name: value for name, value in values.items() if not regulation[name]})
    for xml_id, replacement_xml_id in REPLACED.items():
        regulation = reference_as(model, xml_id, raise_if_not_found=False)
        replacement = reference_as(model, replacement_xml_id, raise_if_not_found=False)
        if regulation and replacement and not regulation.superseded_by_id:
            regulation.superseded_by_id = replacement
