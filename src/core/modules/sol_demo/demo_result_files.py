from .demo_laboratory_content import content_writer
from odoo.addons.sol_laboratory.constants.laboratory_files import RAW_DATA, SYNCED
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_FILE

# The AAS export of the domestic water sample's lead measurement, in its raw data folder.
RAW_DATA_PATH = "AAS/Pb-nong-do.csv"
# The AAS machine that sends a result only with its raw data.
RAW_DATA_MACHINE = "sol_demo.demo_machine_aas_2"


def require_raw_data(env):
    """One AAS machine sends a result only with its raw data."""
    env.ref(RAW_DATA_MACHINE).raw_data_required = True


def seed_result_files(env):
    """The chemistry tester's AAS computer saved the lead concentration of the domestic water sample under test, written
    with its lab code, in the sample's raw data folder, so its draft result can link it as raw data."""
    if env.ref("sol_demo.demo_laboratory_file_bottled_water_lead_raw_data", raise_if_not_found=False):
        return
    sample = env.ref("sol_demo.demo_sample_bottled_water_testing")
    folder = env.ref(f"sol_demo.demo_laboratory_folder_bottled_water_testing_{RAW_DATA}")
    tester = env.ref("sol_demo.demo_res_users_chemistry_tester")
    device = env.ref("sol_demo.demo_laboratory_device_aas_pc")
    file = env[MODEL_LABORATORY_FILE]._get_or_create(folder, RAW_DATA_PATH)
    content = f"mau,dien_tich,nong_do_ppb\n{sample.code},918,3.02\n"
    file._add_version(content=content_writer(env)(content), source=SYNCED, user=tester, device=device)
    env["ir.model.data"]._update_xmlids(
        [
            {
                "xml_id": "sol_demo.demo_laboratory_file_bottled_water_lead_raw_data",
                "record": file,
                "noupdate": True,
            }
        ]
    )
