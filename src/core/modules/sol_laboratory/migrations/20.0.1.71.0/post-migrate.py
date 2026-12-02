from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CALENDAR_EVENT,
    MODEL_LABORATORY_FOLDER,
    MODEL_MAIL_MESSAGE,
    MODEL_RES_LANG,
    MODEL_SAMPLE,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.scheduling import CALENDAR_SYNC_CONTEXT, CALENDAR_SYNC_TOKEN
from odoo.addons.sol_laboratory.services.translations import in_every_language


def migrate(cr, _version):
    # Texts the system wrote in one language before it kept them in every language are written again in each one.
    env = api.Environment(cr, SUPERUSER_ID, {})
    _name_sample_folders(env)
    _title_events(env)
    _keep_result_notices(env)


def _name_sample_folders(env):
    # A sample's folder in use and still named after its category in one language, so not renamed since.
    samples = env[MODEL_SAMPLE]
    langs = [code for code, _name in env[MODEL_RES_LANG].get_installed()]
    folders = env[MODEL_LABORATORY_FOLDER].search(
        [("sample_id", "!=", False), ("category", "!=", False), ("archived_at", "=", False)]
    )
    for folder in folders:
        sample, category = folder.sample_id, folder.category

        def name(lang, sample=sample, category=category):
            return f"{sample.code} {samples._folder_category_label(category, lang)}"

        if folder.name in {name(lang) for lang in langs}:
            folder.name = in_every_language(env, name)


def _title_events(env):
    # The events of tasks, bookings and the rooms of their steps are titled again, as their bookings and tasks name
    # them now.
    events = (
        env[MODEL_CALENDAR_EVENT]
        .with_context(active_test=False, **{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN})
        .search(
            [
                "|",
                "|",
                ("medilab_task_id", "!=", False),
                ("medilab_booking_ids", "!=", False),
                ("machine_booking_id", "!=", False),
            ]
        )
    )
    for event in events:
        if event.machine_booking_id:
            booking, place = event.machine_booking_id, event.step_id.location_id
            event.name = in_every_language(
                env, lambda lang, booking=booking, place=place: booking._event_name(lang, place)
            )
        elif event.medilab_booking_ids:
            event.name = in_every_language(env, event.medilab_booking_ids[:1]._event_name)
        else:
            task = event.medilab_task_id
            event.name = in_every_language(env, lambda lang, task=task: task.with_context(lang=lang).name)


def _keep_result_notices(env):
    # The notices of results sent and rejected, whose subjects named the parameter in one language.
    results = env[MODEL_TEST_RESULT]
    for message in env[MODEL_MAIL_MESSAGE].search([("notification_key", "=like", "test_result:%")]):
        parts = message.notification_key.split(":")
        result = results.browse(int(parts[1])).exists()
        if result:
            message._keep_in_every_language(*result._notice_texts(parts[-1]))
