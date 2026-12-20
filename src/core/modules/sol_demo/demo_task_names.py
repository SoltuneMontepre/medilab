from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK

TESTING_TASK_TYPE = "sol_laboratory.task_type_sample_test"


def name_testing_tasks(env):
    """Name the demo's testing tasks as the system names a testing task, in every language, unless someone renamed
    one since. The data file names its own in English, and the tasks its data opens are named before the module's
    Vietnamese is loaded."""
    tasks = env[MODEL_TASK].search(
        [("type_id", "=", env.ref(TESTING_TASK_TYPE).id), ("document_model", "=", MODEL_SAMPLE_TEST)]
    )
    for task in tasks:
        test = env[MODEL_SAMPLE_TEST].browse(task.document_id).exists()
        if not test:
            continue
        names = test._testing_task_name()
        if task.with_context(lang="en_US").name == names.get("en_US"):
            task.name = names
