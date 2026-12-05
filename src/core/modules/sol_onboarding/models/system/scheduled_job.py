from datetime import timedelta
from typing import TYPE_CHECKING

from dateutil.relativedelta import relativedelta
from lxml.etree import ParserError

from odoo import fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_JOB_ITEM, MODEL_SCHEDULED_JOB
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_ORGANISATION,
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SOURCE,
)
from odoo.addons.sol_onboarding.constants.onboarding import ITEM_FAILED, ITEMS_OPEN, ORGANISATIONS_JOB
from odoo.addons.sol_onboarding.services.adapters.registry import adapter_for
from odoo.addons.sol_onboarding.services.fetcher import UNAVAILABLE, Fetcher, PageSkipped, PageUnavailable, SourceBusy

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_scheduled_job as ScheduledJobBase
else:
    ScheduledJobBase = object


# Tác Vụ Định Kỳ
class ScheduledJob(models.Model, ScheduledJobBase):
    _inherit = MODEL_SCHEDULED_JOB

    def _queue_onboarding_organisations(self):
        # A source starts a refresh when none of its pages are left and its last refresh began over half an interval
        # ago. The cron's schedule is the cadence; the half interval keeps a run by hand, which calls this every time,
        # from starting another, and lets the cron's next pass in even though the last refresh began after the cron.
        now = fields.Datetime.now()
        number = self.interval_number
        interval = {
            "minutes": relativedelta(minutes=number),
            "hours": relativedelta(hours=number),
            "days": relativedelta(days=number),
            "weeks": relativedelta(weeks=number),
            "months": relativedelta(months=number),
        }[str(self.interval_type)]
        recent = now - (now + interval - now) / 2
        for source in self.env[MODEL_ONBOARDING_SOURCE].sudo().search([("enabled", "=", True)]):
            refreshed_at = source.organisations_refreshed_at
            if self._refresh_items(source, *ITEMS_OPEN) or (refreshed_at and refreshed_at > recent):
                continue
            self._start_organisations_refresh(source)

    def _start_organisations_refresh(self, source):
        """Archive what the previous refresh did not see, then queue the first pages of a new refresh."""
        now = fields.Datetime.now()
        previous = source.organisations_refreshed_at
        organisations = self.env[MODEL_ONBOARDING_ORGANISATION].sudo()
        if previous:
            failed = self._refresh_items(source, ITEM_FAILED, stamp=str(fields.Datetime.to_string(previous)))
            seen = organisations.search_count([("source_id", "=", source.id), ("seen_at", ">=", previous)])
            # A refresh that failed or saw nothing proves nothing about what is no longer listed.
            if seen and not failed:
                organisations.search([("source_id", "=", source.id), ("seen_at", "<", previous)]).write(
                    {"active": False}
                )
        source.organisations_refreshed_at = now
        stamp = fields.Datetime.to_string(now)
        for address in adapter_for(source).organisation_list_pages()[: source.page_limit]:
            self._queue_organisation_page(source, stamp, address)

    def _refresh_items(self, source, *statuses, stamp="%"):
        domain = Domain("item_key", "=like", f"organisations:{source.id}:{stamp}:%")
        if statuses:
            domain &= Domain("status", "in", statuses)
        return self.env[MODEL_JOB_ITEM].sudo().search(domain)

    def _queue_organisation_page(self, source, stamp, address):
        self.queue(
            ORGANISATIONS_JOB,
            f"organisations:{source.id}:{stamp}:{address}",
            payload={"source_id": source.id, "stamp": stamp},
        )

    def _handle_onboarding_organisations(self, item):
        return self._handle_page(item, self._refresh_page)

    def _refresh_page(self, item):
        source = self.env[MODEL_ONBOARDING_SOURCE].sudo().browse(item.payload["source_id"]).exists()
        if not source or not source.enabled:
            return
        stamp = item.payload["stamp"]
        address = item.item_key.removeprefix(f"organisations:{source.id}:{stamp}:")
        document = Fetcher(source, f"organisations:{stamp}").fetch(address)
        parsed = adapter_for(source).parse(document, None)
        self.env[MODEL_ONBOARDING_ORGANISATION]._upsert(source, parsed.organisations)
        queued = set(self._refresh_items(source, stamp=stamp).mapped("item_key"))
        for link in parsed.links:
            key = f"organisations:{source.id}:{stamp}:{link}"
            if key not in queued and len(queued) < source.page_limit:
                self._queue_organisation_page(source, stamp, link)
                queued.add(key)

    def _queue_onboarding_crawl(self):
        self.env[MODEL_ONBOARDING_RUN]._finish_settled()

    def _handle_onboarding_crawl(self, item):
        run = item._document().exists()
        # Skipped reasons are kept in the language of the run's log.
        localised = run.with_context(lang=run.requested_by_id.lang)
        try:
            # An item of the AI's refining makes no request to a source.
            if item.payload.get("ai"):
                return localised._refine_page(item)
            return self._handle_page(item, localised._crawl_page)
        finally:
            # A run ends when the job's next pass starts; the run's last page starts one now rather than in a minute.
            if not (run._crawl_items() - item).filtered(lambda other: other.status in ITEMS_OPEN):
                self.env.ref("sol_onboarding.ir_cron_onboarding_crawl").sudo()._trigger()

    def _handle_page(self, item, read_page):
        """Run read_page(item), which fetches and reads one page: a busy source defers the item, a skipped page keeps
        its reason in the item's payload, and a page without content lists nothing. A source that cannot be read defers
        its other pages to the first retry of the page that failed, without spending their attempts."""
        source_id = item.payload["source_id"]
        now = fields.Datetime.now()
        # An uploaded file makes no request, so it waits on no source.
        uploaded = item.payload.get("upload")
        if not uploaded and (unavailable_until := UNAVAILABLE.get(source_id)) and unavailable_until > now:
            return unavailable_until
        try:
            read_page(item)
        except SourceBusy as error:
            return error.until
        except PageUnavailable:
            UNAVAILABLE[source_id] = now + timedelta(minutes=self.retry_delay_minutes)
            raise
        except PageSkipped as error:
            item.payload = {**item.payload, "skipped": str(error)}
        except ParserError:
            # lxml refuses an empty page; it lists nothing.
            return None
        return None
