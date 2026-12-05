from collections import Counter
from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SNAPSHOT,
    MODEL_ONBOARDING_SOURCE,
    MODEL_ONBOARDING_STAGED_RECORD,
)
from odoo.addons.sol_onboarding.constants.onboarding import (
    ITEM_DONE,
    ITEM_FAILED,
    ITEMS_OPEN,
    RUN_DONE,
    RUN_FAILED,
    RUN_RUNNING,
)
from odoo.addons.sol_onboarding.services.adapters.base import Parsed
from odoo.addons.sol_onboarding.services.adapters.registry import adapter_for
from odoo.addons.sol_onboarding.services.fetcher import Fetcher, PageSkipped, PageUnavailable
from odoo.addons.sol_onboarding.services.parsing import pdf_text

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_run as OnboardingRunCrawlBase
else:
    OnboardingRunCrawlBase = object


def _payload(item) -> dict:
    """The payload of a crawl item, which the job framework stores as JSON."""
    return item.payload if isinstance(item.payload, dict) else {}


def _error(item) -> str:
    """The error a failed crawl item reports."""
    error = (item.last_error or "").strip()
    # A retried failure keeps its traceback, whose last line is the exception class and, when it has one, its message.
    if error.startswith("Traceback"):
        last = error.rpartition("\n")[2]
        error = last.partition(": ")[2] if ": " in last else last
    return error


# Lượt Thu Thập: crawling its pages and reporting when it ends.
class OnboardingRunCrawl(models.Model, OnboardingRunCrawlBase):
    _inherit = MODEL_ONBOARDING_RUN

    def _crawl_page(self, item):
        """Fetch the item's page, keep it, stage what it lists and queue the pages it links to."""
        # A batch claims its items at once; one cancelled since must not fetch.
        self.invalidate_recordset(["state"])
        if not self or self.state != RUN_RUNNING:
            return
        payload = item.payload
        source = self.env[MODEL_ONBOARDING_SOURCE].sudo().browse(payload["source_id"]).exists()
        uploaded = payload.get("upload")
        if uploaded:
            fetched = self._scope_fetched()
        elif not source.enabled:
            raise PageSkipped(self.env._("source turned off"))
        else:
            try:
                fetched = Fetcher(source, f"run:{self.id}").fetch(item.item_key.partition(":")[2])
            except PageUnavailable:
                if not self._checks_scope_file(item):
                    raise
                # The file is read; retrying would only delay the end of the run for a check.
                item.payload = {**payload, "unreachable": True}
                return
        snapshot = self.env[MODEL_ONBOARDING_SNAPSHOT]._keep(self, source, fetched)
        if fetched.content_type == "pdf" and not pdf_text(fetched.body):
            raise PageSkipped(self.env._("PDF without text"))
        adapter = adapter_for(source)
        parsed = Parsed(adapter.uploaded_scope(fetched.body)) if uploaded else adapter.parse(fetched, payload["sector"])
        # Transactions run at REPEATABLE READ: a cancel committed during the fetch makes the lock raise a serialization
        # error, and one not yet committed a LockError. The item is retried, which counts one attempt, and the retry
        # sees the cancel.
        self.lock_for_update(allow_referencing=True)
        self.invalidate_recordset(["state"])
        if self.state != RUN_RUNNING:
            return
        staged = self.env[MODEL_ONBOARDING_STAGED_RECORD]._stage(snapshot, parsed.records)
        # What the log reports of the page beyond its fetch: the AI's refining of the scope lines it just staged.
        notes = staged._refine_with_ai()
        dropped = sum(not self._queue_page(source, link, payload["sector"]) for link in parsed.links)
        if dropped:
            notes["dropped"] = dropped
        if notes:
            item.payload = {**payload, **notes}

    @api.model
    def _finish_settled(self):
        """End every running run with no page left to handle: failed when a page failed, done otherwise."""
        for run in self.search([("state", "=", RUN_RUNNING)]):
            statuses = set(run._crawl_items().mapped("status"))
            if not statuses & set(ITEMS_OPEN):
                run._finish(RUN_FAILED if ITEM_FAILED in statuses else RUN_DONE)

    def _checks_scope_file(self, item) -> bool:
        """Whether the item is a page of the run's organisation, fetched to check the run's scope file against."""
        payload = _payload(item)
        return bool(self.scope_file) and not payload.get("upload") and payload.get("sector") is None

    def _report(self):
        """The counts and the log of the run, from its items and what it kept, in the context's language."""
        self.ensure_one()
        run = self.sudo()
        items = run._crawl_items().sorted("id")
        lines = []
        for item in items:
            address = (item.item_key or "").partition(":")[2]
            payload = _payload(item)
            if "unreachable" in payload:
                lines.append(
                    self.env._(
                        "%s: the source could not be reached; the scope file was not checked against it.", address
                    )
                )
            elif item.status == ITEM_FAILED:
                lines.append(self.env._("failed %(address)s: %(error)s", address=address, error=_error(item)))
            elif "skipped" in payload:
                lines.append(self.env._("skipped %(address)s: %(reason)s", address=address, reason=payload["skipped"]))
            elif item.status == ITEM_DONE and payload.get("upload"):
                lines.append(self.env._("read the uploaded file %s", address))
            elif item.status == ITEM_DONE:
                lines.append(self.env._("fetched %s", address))
            if "ai_lines" in payload:
                lines.append(self.env._("AI suggestions: %s scope lines", payload["ai_lines"]))
            if "ai_unavailable" in payload:
                lines.append(self.env._("AI suggestions unavailable: %s", payload["ai_unavailable"]))
            if dropped := payload.get("dropped"):
                lines.append(self.env._("%s pages not queued: page limit", dropped))
        kinds = Counter(run.staged_record_ids.mapped("kind"))
        labels = self.env[MODEL_ONBOARDING_STAGED_RECORD]._fields["kind"]._description_selection(self.env)
        lines += [f"{label}: {kinds[kind]}" for kind, label in labels if kinds[kind]]
        if not items:
            lines.append(self.env._("No turned-on source reads this organisation or these sectors."))
        if run.scope_file and not run.organisation_id:
            lines.append(
                self.env._(
                    "No listed organisation has the accreditation number of the uploaded file to check it against."
                )
            )
        return {
            "page_count": len(run.snapshot_ids),
            "skipped_count": len(items.filtered(lambda item: "skipped" in _payload(item))),
            "staged_count": len(run.staged_record_ids),
            "log": "\n".join(lines),
        }
