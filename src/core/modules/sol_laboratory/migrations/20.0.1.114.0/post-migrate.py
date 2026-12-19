from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_UI_VIEW, MODEL_RES_LANG, MODEL_TASK, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# The task lists' column of the task's type, labelled "Category" before, which read as the units' category.
CHANGED = [
    ("ir.model.fields", "field_medilab_task__display_category"),
    (MODEL_IR_UI_VIEW, "view_medilab_task_list"),
    (MODEL_IR_UI_VIEW, "view_medilab_task_finished_list"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
    env = api.Environment(cr, SUPERUSER_ID, {})
    tasks = env[MODEL_TASK].with_context(active_test=False).search([])
    # Queues were named in the company's language only.
    env.add_to_compute(tasks._fields["queue_name"], tasks)
    env.flush_all()
    _name_after_documents_in_every_language(env, tasks)


def _name_after_documents_in_every_language(env, tasks):
    # A task the system named after its document, such as a draft report, read the document's name in one language
    # and wrote it in every language; it is named again in each one, unless someone renamed it since.
    langs = [code for code, _name in env[MODEL_RES_LANG].get_installed()]
    for task in tasks.filtered(lambda task: task.linked_by_system and task.document_model in env):
        document = env[task.document_model].browse(task.document_id).exists()
        if not document:
            continue
        kinds = {lang: task.type_id.with_context(lang=lang).name for lang in langs}
        stored = {lang: task.with_context(lang=lang).name for lang in langs}
        for name_of in _document_names(document):
            names = {lang: f"{kinds[lang]}: {name_of(lang)}" for lang in langs}
            copied = {lang: {f"{kinds[lang]}: {name_of(other)}" for other in langs} for lang in langs}
            if stored != names and all(stored[lang] in copied[lang] for lang in langs):
                task.name = names
                break


def _document_names(document):
    """The ways a task may have named its document, each a function of the language: by its name now, and a report by
    the name it had while it was a draft."""
    names = [lambda lang: document.with_context(lang=lang).display_name]
    if document._name == MODEL_TEST_REPORT:
        code = document.sudo().request_id.code
        names.append(lambda lang: document.with_context(lang=lang).env._("Draft report of %s", code))
    return names
