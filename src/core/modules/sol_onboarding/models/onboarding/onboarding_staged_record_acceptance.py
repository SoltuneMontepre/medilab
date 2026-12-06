from collections import defaultdict
from typing import TYPE_CHECKING

import psycopg2

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import format_list, mute_logger

from odoo.addons.sol_laboratory.constants.models import MODEL_TESTING_FIELD, MODEL_TESTING_METHOD
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model, record_as
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import (
    ACTION_CREATE,
    ACTION_UPDATE,
    ASKED_KEYS,
    KIND_CERTIFICATE,
    KIND_MODELS,
    KIND_NEEDS,
    KIND_PARAMETER_METHOD,
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    KIND_TESTING_FIELD,
    KIND_TESTING_METHOD,
    STAGED_ACCEPTED,
    STAGED_TO_REVIEW,
    WITHOUT_LINES,
)
from odoo.addons.sol_onboarding.constants.xml_ids import ACCEPT_ACTION
from odoo.addons.sol_onboarding.models.onboarding.onboarding_staged_record_matching import (
    CODE_KINDS,
    normalize_code,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_staged_record as OnboardingStagedRecordAcceptanceBase
else:
    OnboardingStagedRecordAcceptanceBase = object

# Values a Laboratory record of each kind takes from the staged value field of the same name.
LABORATORY_KEYS = {
    KIND_CERTIFICATE: ("code", "issuing_body", "valid_from", "valid_until"),
    KIND_TESTING_FIELD: ("code", "name"),
    KIND_TESTING_METHOD: ("code", "name", "field_id"),
    KIND_SAMPLE_TYPE: ("name",),
    KIND_TEST_PARAMETER: ("name", "main_group_id"),
    KIND_PARAMETER_METHOD: ("department_id",),
}
# The Laboratory field each need key fills with the record its staged record became.
NEED_FIELDS = {
    "field_key": "field_id",
    "parameter_key": "parameter_id",
    "method_key": "method_id",
    "sample_type_key": "sample_type_id",
}
# Values each record needs its own of: asked only when one record misses it; several that miss it are refused and
# accepted one at a time.
ONE_RECORD_KEYS = ("code", "department_id")


# Bản Ghi Chờ Duyệt: accepting turns it into Laboratory master data.
class OnboardingStagedRecordAcceptance(models.Model, OnboardingStagedRecordAcceptanceBase):
    _inherit = MODEL_ONBOARDING_STAGED_RECORD

    def action_accept(self):
        """Accept the records, or ask once for each value they miss. The result lists the refused records, else tells
        why scope lines of the accepted certificates stay to review."""
        self._check_permission("edit")
        updates = self._match_again()
        if not updates and self._asked_values():
            action = self.env["ir.actions.act_window"]._for_xml_id(ACCEPT_ACTION)
            action["context"] = {"default_staged_record_ids": [Command.set(self.ids)]}
            return action
        refused = updates | (self - updates)._accept_each()
        if refused:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Refused Staged Records"),
                "res_model": MODEL_ONBOARDING_STAGED_RECORD,
                "views": [(False, "list"), (False, "form")],
                "domain": [("id", "in", refused.ids)],
            }
        staying = self._staying_lines_message()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "warning" if staying else "success",
                "message": staying or self.env._("Staged records accepted: %s.", len(self)),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _staying_lines_message(self) -> str:
        """Why the scope lines of the accepted certificates among the records stay to review, empty when none does."""
        staying = self.filtered(
            lambda record: record.kind == KIND_CERTIFICATE and record.state == STAGED_ACCEPTED
        ).child_ids.filtered(lambda child: child.kind == KIND_SCOPE_LINE and child.state == STAGED_TO_REVIEW)
        incomplete = staying.filtered(lambda line: not line.scope_line_complete)
        unconfirmed = (staying - incomplete).filtered(lambda line: line._unconfirmed_needs())
        unready = (staying - incomplete - unconfirmed).filtered(lambda line: line._misses_way_values())
        refused = staying - incomplete - unconfirmed - unready
        reasons = []
        if incomplete:
            reasons.append(self.env._("%s need a parameter and a sample type", len(incomplete)))
        if unconfirmed:
            reasons.append(self.env._("%s have suggested matches to confirm or clear", len(unconfirmed)))
        if unready:
            reasons.append(self.env._("%s need a unit or a department", len(unready)))
        if refused:
            reasons.append(self.env._("%s were refused, each with its message", len(refused)))
        return self.env._("Scope lines stay to review: %s.", format_list(self.env, reasons)) if reasons else ""

    def _match_again(self):
        """Match again the records, and the methods of their scopes, that propose to create a code Laboratory has
        since been given. Returns the records of self that now propose an update, each with its message, so their
        changes are reviewed before they are accepted."""
        stale = (self | self.child_ids).filtered(
            lambda record: (
                record.state == STAGED_TO_REVIEW
                and record.action == ACTION_CREATE
                and record.kind in CODE_KINDS
                and bool(record._find_match()[1])
            )
        )
        stale._match()
        updates = (stale & self).filtered(lambda record: record.action == ACTION_UPDATE)
        updates.error = self.env._("Laboratory now has this code with other values. Review the changes, then accept.")
        return updates

    def _accept_each(self):
        """Accept each record in a savepoint with the records it needs, so a refusal leaves it and them to review and
        keeps the others. The scope lines of a certificate among them are left to the certificate, which accepts its
        complete lines and keeps the others to review. Lines without their certificate accept it first, with its
        methods and none of its other lines; when it is refused, they are refused with its message, without accepting
        it again. Returns the refused records, each with its error."""
        refused = self.browse()
        to_review = self.filtered(lambda record: record.state == STAGED_TO_REVIEW)
        covered = to_review.filtered(lambda record: record.kind == KIND_CERTIFICATE).child_ids.filtered(
            lambda child: child.kind == KIND_SCOPE_LINE
        )
        refused_certificates = {}
        # The certificate of selected lines that is not selected itself is accepted first, without its other lines, so
        # a line refused for its own reason does not undo it for the lines after it.
        lines = (to_review - covered).filtered(
            lambda record: record.kind == KIND_SCOPE_LINE and record.scope_line_complete
        )
        for certificate in lines.parent_id.filtered(lambda parent: parent.state == STAGED_TO_REVIEW) - self:
            if not certificate.with_context(**{WITHOUT_LINES: True})._accept_in_savepoint():
                refused_certificates[certificate] = certificate.error
        # Certificates go first, so the methods of their scope are accepted with them.
        for record in (self - covered).sorted(lambda record: record.kind != KIND_CERTIFICATE):
            # Accepted already, as a record that one before it needs.
            if record in to_review and record.state == STAGED_ACCEPTED:
                continue
            certificate = record.parent_id if record.kind == KIND_SCOPE_LINE else None
            if certificate in refused_certificates:
                record.error = refused_certificates[certificate]
            elif record._accept_in_savepoint():
                continue
            refused |= record
        return refused

    def _accept_in_savepoint(self) -> bool:
        """Accept the record in a savepoint with the records it needs. A UserError, which ValidationError and
        AccessError are, or a refused database constraint refuses it and keeps the message as its error. Returns
        whether it is accepted."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint(), mute_logger("odoo.sql_db"):
                self._accept_one()
        except psycopg2.IntegrityError as error:
            self.error = self._constraint_message(error)
            return False
        except UserError as error:
            self.error = str(error)
            return False
        return self.state == STAGED_ACCEPTED

    def _constraint_message(self, error) -> str:
        """The message of the refused constraint, from the model of its table, as Odoo gives it for a form."""
        table = error.diag.table_name
        model = next(
            (dynamic_model(self.env, name) for name, cls in self.env.registry.items() if cls._table == table),
            self.env["base"],
        )
        return model._sql_error_to_message(error)

    def _accept_one(self):
        """Accept the to-review records it needs, then create, link or update its Laboratory record as the current
        user, in the user's language."""
        self.ensure_one()
        if self.state != STAGED_TO_REVIEW:
            raise UserError(self.env._("Only staged records to review can be accepted."))
        if self.match_suggested:
            raise UserError(self.env._("Confirm or clear the suggested match of %s first.", self._describe()))
        model = dynamic_model(self.env, KIND_MODELS[self._kind()])
        if self.kind == KIND_SCOPE_LINE:
            self._accept_scope_line(model)
            return
        for field, need in self._needs().items():
            if need.state == STAGED_TO_REVIEW:
                need._accept_one()
            elif not need and field not in ASKED_KEYS.get(self._kind(), ()):
                self._refuse_need(model._fields[field])
        if missing := self._own_missing_values():
            labels = [self._fields[key]._description_string(self.env) for key in missing]
            raise UserError(
                self.env._(
                    "%(record)s needs these values first: %(values)s.",
                    record=self._describe(),
                    values=format_list(self.env, labels),
                )
            )
        record = self._accept_certificate(model) if self.kind == KIND_CERTIFICATE else self._laboratory_record(model)
        self._mark_accepted(record)
        if self.env.context.get(WITHOUT_LINES):
            return
        # Accepted after the certificate, which each line needs; a refused line stays to review with its error.
        for line in self._complete_scope_lines():
            line._accept_in_savepoint()

    def _mark_accepted(self, record):
        self.write(
            {
                "state": STAGED_ACCEPTED,
                "record_model": record._name,
                "record_id": record.id,
                "reviewed_by_id": self.env.user.id,
                "reviewed_at": fields.Datetime.now(),
                "error": False,
            }
        )

    def _refuse_need(self, field):
        label = field._description_string(self.env)
        raise UserError(
            self.env._(
                "The staged %(need)s that %(record)s needs is neither to review nor accepted.",
                need=label,
                record=self._describe(),
            )
        )

    def _accept_certificate(self, model):
        """Create, link or update the certificate and accept the to-review methods of its scope into the catalog:
        a matched method, or one with the same code, is kept unchanged and a new one is created in its testing field.
        Methods whose codes differ only in case, spaces and compatibility forms make one method, under a matched
        method's own code. A method to update stays to review, so its changes are accepted on their own."""
        certificate = self._laboratory_record(model)
        catalog = self.env[MODEL_TESTING_METHOD].with_context(active_test=False)
        groups = defaultdict(self.browse)
        for method in self._scope_methods():
            groups[normalize_code(method.code or "")] |= method
        for group in groups.values():
            self._accept_method_group(group, catalog)
        return certificate

    def _accept_method_group(self, group, catalog):
        """Accept the certificate's scope methods whose codes make one method into the matched method, the catalog
        method with their code, or a new one."""
        matched = catalog
        field = self.env[MODEL_TESTING_FIELD]
        for method in group:
            found = record_as(method._matched_record(), catalog)
            if method.action != ACTION_CREATE and not found:
                raise UserError(
                    self.env._("The matched record of %s no longer exists. Set the match again.", method._describe())
                )
            matched = matched or found
            if method.action != ACTION_UPDATE:
                field = field or method._method_field()
        to_accept = group.filtered(lambda method: method.action != ACTION_UPDATE)
        if not to_accept:
            return
        code = matched.code or group[0].code
        record = (
            matched
            or catalog.search([("code", "=", code)], limit=1)
            or catalog.with_context(lang=self.lang).create(
                {"code": code, "name": group[0].name or code, "field_id": (field or self.field_id).id}
            )
        )
        for method in to_accept:
            method._mark_accepted(record)

    def _scope_methods(self):
        """The staged methods of a certificate's scope that are to review, in the order they were staged."""
        if self.kind != KIND_CERTIFICATE:
            return self.browse()
        return self.child_ids.filtered(
            lambda child: child.kind == KIND_TESTING_METHOD and child.state == STAGED_TO_REVIEW
        ).sorted("id")

    def _method_field(self):
        """The testing field of a staged method: the edited one, else the one its staged testing field became, which
        is accepted first when still to review. Empty when it has neither. A method to create refuses a staged testing
        field that the source names but that is neither to review nor accepted."""
        needs = self._needs()
        need = needs.get("field_id", self.browse())
        if need.state == STAGED_TO_REVIEW:
            need._accept_one()
        elif "field_id" in needs and not need and self.action == ACTION_CREATE and self._field_named():
            self._refuse_need(self._fields["field_id"])
        return self.field_id or self.env[MODEL_TESTING_FIELD].browse(need.record_id)

    def _field_named(self) -> bool:
        return bool(self._effective_values().get("field_key"))

    def _laboratory_record(self, model):
        """Create the record, or link or update the matched one, writing only the values that differ. The name is
        written in the staged language, the other values in the user's. Active is never written, so an archived record
        stays archived."""
        if self.action == ACTION_CREATE:
            values = self._laboratory_values()
            if values.get("name"):
                # As a create in the staged language stores it: in that language and as the source text, with the
                # Vietnamese name a sample type or test parameter is staged with.
                names = {"en_US": values["name"], self.lang: values["name"]}
                if name_vi := self._effective_values().get("name_vi"):
                    names["vi_VN"] = name_vi
                values["name"] = names
            return model.create(values)
        record = self._matched_record().with_env(model.env)
        if not record:
            raise UserError(self.env._("The matched record no longer exists. Set the match again."))
        if self.action == ACTION_UPDATE:
            values = self._laboratory_values()
            changed = {key: values[key] for key, _current, _wanted in self._differences(record.id)}
            record.write({key: value for key, value in changed.items() if key != "name"})
            if "name" in changed:
                record.with_context(lang=self.lang).write({"name": changed["name"]})
        return record

    def _needs(self) -> dict:
        """The staged record each need names, by the Laboratory field it fills; an edited value takes its place."""
        values = self._effective_values()
        needs = {}
        for key, kind in KIND_NEEDS.get(self._kind(), {}).items():
            field = NEED_FIELDS[key]
            if not values.get(field):
                needs[field] = self._resolve_need(kind, values.get(key) or "").with_env(self.env)
        return needs

    def _own_missing_values(self) -> list[str]:
        """The asked keys a record to create has no value for; a staged record that a need names gives its key. A
        certificate misses the testing field when a method of its scope to create misses one, and gives it to them."""
        self.ensure_one()
        if self.kind == KIND_CERTIFICATE:
            # A method whose source names a testing field it cannot have is refused instead.
            fieldless = any(
                method._own_missing_values() and not method._field_named() for method in self._scope_methods()
            )
            return ["field_id"] if fieldless and not self.field_id else []
        if self.kind == KIND_SCOPE_LINE:
            return ["department_id"] if self.scope_line_complete and self._misses_department() else []
        if self.action != ACTION_CREATE:
            return []
        needs = self._needs()
        return [key for key in ASKED_KEYS.get(self._kind(), ()) if not self[key] and not needs.get(key)]

    def _missing_values(self) -> dict:
        """The asked keys that the to-review records, or the to-review records they need at any depth, have no value
        for, each with every staged record that misses it. The methods and scope lines of a certificate among them
        count through the certificate, which gives its methods their testing field."""
        to_review = self.filtered(lambda record: record.state == STAGED_TO_REVIEW)
        covered = to_review.filtered(lambda record: record.kind == KIND_CERTIFICATE).child_ids
        missing = defaultdict(self.browse)
        for record in to_review - covered:
            for key in record._own_missing_values():
                missing[key] |= record
            for key, records in record._needed_records()._missing_values().items():
                missing[key] |= records
        return dict(missing)

    def _asked_values(self) -> dict:
        """The missing values the accept window asks; a value each record needs its own of only when one misses it. Scope
        lines share the department of the ways of testing they create, so it is asked once for all of them."""
        return {
            key: records
            for key, records in self._missing_values().items()
            if len(records) == 1 or key not in ONE_RECORD_KEYS or set(records.mapped("kind")) == {KIND_SCOPE_LINE}
        }

    def _needed_records(self):
        """The staged records accepting the record accepts first: what it needs; for a certificate, what the methods
        of its scope to create or link need and the parameters of its complete scope lines; for a complete scope line,
        its certificate and parameters too. An incomplete scope line needs nothing, since accepting it is refused."""
        self.ensure_one()
        if self.kind == KIND_SCOPE_LINE and not self.scope_line_complete:
            return self.browse()
        needs = self.browse().union(*self._needs().values())
        for method in self._scope_methods().filtered(lambda method: method.action != ACTION_UPDATE):
            needs |= self.browse().union(*method._needs().values())
        if self.kind == KIND_SCOPE_LINE:
            needs |= self.parent_id | self._live_parameter_records()
        for line in self._complete_scope_lines():
            needs |= line._live_parameter_records()
        return needs

    def _describe(self) -> str:
        """The kind and the value of the record, such as "Test Parameter pH"."""
        kind = dict(self._fields["kind"]._description_selection(self.env))[self._kind()]
        return f"{kind} {self.display_value or self.external_key}"

    def _laboratory_values(self) -> dict:
        """The values of its Laboratory record: the shown values, and the record each need became."""
        self.ensure_one()
        values = {key: self._fields[key].convert_to_write(self[key], self) for key in LABORATORY_KEYS[self._kind()]}
        values.update({field: need.record_id for field, need in self._needs().items()})
        if self.kind == KIND_TEST_PARAMETER:
            values["group_ids"] = [Command.set([values["main_group_id"]])]
        return values
