from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_PORTION

# The samples two departments test, by the end of their xml id; Chemistry tests the last one in two sampling groups.
SPLIT_SAMPLES = ("reception_good", "label_scan", "portions_three")


def seed_sample_portions(env):
    """Split the samples two departments test into a portion for each department and sampling group, as printing their
    labels does. A portion keeps its sampling requirement's container and preservation in every language, and Odoo
    loads the Vietnamese of the demo requirements only after the module's data files, so the split runs once they are
    loaded. Safe to run again."""
    samples = [env.ref(f"sol_demo.demo_sample_{name}", raise_if_not_found=False) for name in SPLIT_SAMPLES]
    env[MODEL_SAMPLE_PORTION]._split_samples([sample.id for sample in samples if sample])
