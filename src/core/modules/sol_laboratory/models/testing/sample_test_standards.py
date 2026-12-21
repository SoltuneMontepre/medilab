from typing import TYPE_CHECKING, NamedTuple

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.tools import format_date, formatLang

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_MEASUREMENT_UNIT,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.services.number_text import plain_digits

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestStandardsBase
else:
    SampleTestStandardsBase = object

# How the panel states a test's accreditation.
ACCREDITED = "accredited"
SUBCONTRACTED = "subcontracted"
UNLOCKED = "unlocked"
LOCKED = "locked"
LAPSED = "lapsed"
NOT_ACCREDITED = "not_accredited"
# Decimals two values are compared to, so a value on the limit is not above it by a rounding error.
COMPARE_DIGITS = 12


class Limit(NamedTuple):
    """A regulation limit as the panel reads it, from the catalog or from a result's copy."""

    min_set: bool
    min_value: float
    max_set: bool
    max_value: float
    decimals: int
    text: str
    unit: models.BaseModel


# Chỉ Tiêu Của Mẫu: the standards a test is done and compared under, shown on every screen of its testing work.
class SampleTestStandards(models.Model, SampleTestStandardsBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # The method's standard, the accreditation, the regulation's limit, LOD and LOQ and their warnings, as one panel.
        standards_html = fields.Html(string="Standards", compute="_compute_standards_html", sanitize=False)
        # False when the method the test follows has no steps.
        method_has_steps = fields.Boolean(compute="_compute_standards_html")

    @api.depends_context("lang")
    @api.depends(
        "parameter_method_id",
        "parameter_id",
        "sample_id.sample_type_id",
        "sample_id.regulation_id",
        "is_accredited",
        "outside_accreditation",
        "accreditation_locked",
        "accreditation_unlocked_at",
        "result_ids.is_replaced",
        "booking_ids.status",
        "booking_ids.method_id",
    )
    def _compute_standards_html(self):
        for test in self:
            standards = test._standards()
            test.standards_html = test._standards_markup(standards)
            test.method_has_steps = standards["has_steps"]

    def _latest_result(self):
        self.ensure_one()
        return self.sudo().result_ids.filtered(lambda result: not result.is_replaced)[:1]

    def _standards(self, result=None):
        """The standards of the test as plain values: its method, its accreditation, its sample's regulation with the
        limit for its parameter, LOD and LOQ, and the warnings they give. They are read from the result's copy once a
        result exists, ``result`` or the latest, and from the catalog before."""
        self.ensure_one()
        test = self.sudo()
        result = (result.sudo() if result else None) or test._latest_result()
        way = result.parameter_method_id if result else test.way_id
        # Before a result, the method is the one whose steps the test shows, so the panel says it has none only then.
        method = (way.method_id if result else None) or test._steps_method()
        regulation = test.sample_id.regulation_id
        lod, loq, unit = test._detection_limits(result, way)
        limit = test._limit(result)
        comparison = bool(result.comparison_requested) if result else test._comparison_requested()
        return {
            "method_code": method.code or "",
            "method_name": method.name or "",
            "has_steps": bool(method.step_ids) if method else True,
            **test._accreditation_state(way, result),
            "regulation_id": regulation.id or False,
            "regulation_code": regulation.code or "",
            "regulation_name": regulation.name or "",
            "comparison": comparison,
            "limit": test._limit_text(limit) if comparison else "",
            "limit_clause": test._limit_clause() if comparison else "",
            "lod": test._number(lod, unit),
            "loq": test._number(loq, unit),
            "warnings": test._lapse_warnings(result)
            + test._standard_warnings(regulation, comparison, limit, loq, unit),
        }

    def _accreditation_state(self, way, result=None):
        """How the test is accredited, with the certificates that cover it or who unlocked it and why."""
        self.ensure_one()
        values = {"certificates": [], "unlocked_by": "", "unlocked_at": "", "unlock_reason": ""}
        if not way:
            return {**values, "accreditation": "", "accreditation_label": ""}
        if way.subcontractor_id:
            return {**values, "accreditation": SUBCONTRACTED, "accreditation_label": self.env._("Subcontracted")}
        lapsed = self._lapsed_certificate(result)
        if lapsed:
            return {
                **values,
                "accreditation": LAPSED,
                "accreditation_label": self.env._("Accreditation lapsed: renewal pending"),
                "certificates": self._certificate_values(lapsed),
            }
        if self.outside_accreditation and self.accreditation_unlocked_at:
            return {
                **values,
                "accreditation": UNLOCKED,
                "accreditation_label": self.env._("Not accredited"),
                "unlocked_by": self.accreditation_unlocked_by_id.name or "",
                "unlocked_at": format_date(self.env, self.accreditation_unlocked_at),
                "unlock_reason": self.accreditation_unlock_reason or "",
            }
        if self.accreditation_locked:
            return {
                **values,
                "accreditation": LOCKED,
                "accreditation_label": self.env._("Locked: outside accreditation"),
            }
        key = (way.method_id.id, self.parameter_id.id, self.sample_id.sample_type_id.id)
        certificates = (
            self.env[MODEL_ACCREDITATION_SCOPE_LINE]
            ._covering_certificates({key})
            .get(key, self.env[MODEL_ACCREDITATION_CERTIFICATE])
        )
        if not certificates:
            return {**values, "accreditation": NOT_ACCREDITED, "accreditation_label": self.env._("Not accredited")}
        return {
            **values,
            "accreditation": ACCREDITED,
            "accreditation_label": self.env._("Accredited"),
            "certificates": self._certificate_values(certificates),
        }

    def _certificate_values(self, certificates):
        return [
            {
                "id": certificate.id,
                "code": certificate.code,
                "valid_until": format_date(self.env, certificate.valid_until) if certificate.valid_until else "",
            }
            for certificate in certificates.sorted("code")
        ]

    def _lapsed_certificate(self, result=None):
        """The certificate whose lapse the test relies on: the one its result was entered under, or before a result,
        the one that alone covers the open test."""
        self.ensure_one()
        if result:
            return result.lapsed_certificate_id
        return self.lapsed_certificate_id

    def _lapse_warnings(self, result=None):
        """The warning that the report of a result entered during a lapse is held, or will be."""
        self.ensure_one()
        lapsed = self._lapsed_certificate(result)
        if not lapsed:
            return []
        closed_at = lapsed._lapse_closed_at()
        if result and closed_at and result.create_date <= closed_at:
            return []
        return [
            self.env._(
                "%s's renewal is pending: the report is held from the customer until the renewed certificate is valid "
                "and quality assurance approves the risk assessment of the lapse.",
                lapsed.code,
            )
        ]

    def _detection_limits(self, result, way):
        """The LOD, LOQ and their unit: the result's copy, or the way's on the sample's type."""
        if result:
            return result.lod, result.loq, result.unit_id
        applicability = way._applicability(self.sample_id.sample_type_id) if way else None
        if not applicability:
            return False, False, self.env[MODEL_MEASUREMENT_UNIT]
        return applicability.lod, applicability.loq, applicability.unit_id

    def _limit(self, result):
        """The limit for the parameter on the sample's own type: the result's copy, or the regulation's; None without
        one."""
        if result:
            if not (result.limit_min_set or result.limit_max_set or result.limit_text):
                return None
            return Limit(
                result.limit_min_set,
                result.limit_min,
                result.limit_max_set,
                result.limit_max,
                result.limit_decimals,
                result.limit_text or "",
                result.limit_unit_id,
            )
        limit = self.sample_id.regulation_id.limit_ids.filtered(
            lambda line: line.parameter_id == self.parameter_id and line.sample_type_id == self.sample_id.sample_type_id
        )[:1]
        if not limit:
            return None
        return Limit(
            limit.min_set,
            limit.min_value,
            limit.max_set,
            limit.max_value,
            limit.decimals,
            limit.limit_text or "",
            limit.unit_id,
        )

    def _limit_clause(self):
        """The clause of the regulation that sets the limit for the test's parameter on its sample type."""
        self.ensure_one()
        sample = self.sample_id.sudo()
        limit = sample.regulation_id.limit_ids.filtered(
            lambda line: line.parameter_id == self.parameter_id and line.sample_type_id == sample.sample_type_id
        )[:1]
        return limit.clause or ""

    def _limit_text(self, limit):
        if not limit:
            return ""
        low = limit.min_set and formatLang(
            self.env, limit.min_value, digits=limit.decimals or plain_digits(limit.min_value)
        )
        high = limit.max_set and formatLang(
            self.env, limit.max_value, digits=limit.decimals or plain_digits(limit.max_value)
        )
        if low and high:
            shown = f"{low} – {high}"
        elif high:
            shown = f"≤ {high}"
        elif low:
            shown = f"≥ {low}"
        else:
            return limit.text
        return " ".join(part for part in (shown, limit.unit.name or "") if part)

    def _number(self, value, unit):
        if value is False or value is None:
            return ""
        shown = formatLang(self.env, value, digits=plain_digits(value))
        return " ".join(part for part in (shown, unit.name or "") if part)

    def _standard_warnings(self, regulation, comparison, limit, loq, unit):
        """What to raise before testing: the LOQ above the limit's maximum, no limit for the sample's own type, or a
        regulation no longer in force."""
        warnings = []
        if comparison and limit and limit.max_set and loq is not False and loq is not None:
            if not unit or not limit.unit or unit.category_id != limit.unit.category_id:
                warnings.append(
                    self.env._(
                        "The LOQ and the limit are in units that cannot be compared, so whether this method can "
                        "measure down to the limit is not checked."
                    )
                )
            elif round(loq * unit.factor / limit.unit.factor, COMPARE_DIGITS) > round(limit.max_value, COMPARE_DIGITS):
                warnings.append(
                    self.env._(
                        "The LOQ (%(loq)s) is above the limit (%(limit)s): this method cannot show a result below the "
                        "limit.",
                        loq=self._number(loq, unit),
                        limit=self._limit_text(limit),
                    )
                )
        if comparison and not limit:
            warnings.append(
                self.env._(
                    "%(regulation)s has no limit for %(parameter)s on %(sample_type)s: the result can only be assessed "
                    "as insufficient basis.",
                    regulation=regulation.code,
                    parameter=self.parameter_id.display_name,
                    sample_type=self.sample_id.sample_type_id.display_name,
                )
            )
        if regulation and not regulation.active:
            warnings.append(
                self.env._(
                    "%s is archived: the Lab Head confirms the basis before the report is issued.", regulation.code
                )
            )
        elif regulation and regulation._expired(self.env[MODEL_SAMPLE]._company_today()):
            warnings.append(
                self.env._(
                    "%(regulation)s is no longer in force since %(day)s: the Lab Head confirms the basis before the "
                    "report is issued.",
                    regulation=regulation.code,
                    day=format_date(self.env, regulation.valid_until),
                )
            )
        return warnings

    @api.model
    def _standards_markup(self, standards):
        """The standards as the panel shows them on a form."""
        rows = []

        def row(label, content):
            rows.append(Markup("<tr><th class='pe-3 text-nowrap align-top'>%s</th><td>%s</td></tr>") % (label, content))

        def link(path, record_id, text):
            return Markup("<a href='/odoo/%s/%s' target='_blank'>%s</a>") % (path, record_id, text)

        if standards["method_code"]:
            latest_result = self._latest_result()
            way = latest_result.parameter_method_id if latest_result else self.way_id
            method_record = (way.method_id if latest_result else None) or self._steps_method()
            method = (
                link("testing-methods", method_record.id, standards["method_code"])
                if method_record
                else escape(standards["method_code"])
            )
            if standards["method_name"] and standards["method_name"] != standards["method_code"]:
                method += Markup(" · ") + escape(standards["method_name"])
            if not standards["has_steps"]:
                method += Markup(" <span class='text-warning'>(%s)</span>") % self.env._("no steps")
            row(self.env._("Method"), method)
        if standards["accreditation"]:
            content = escape(standards["accreditation_label"])
            if standards["certificates"]:
                certificates = [
                    link("accreditation-certificates", certificate["id"], certificate["code"])
                    + (
                        Markup(" (%s)") % self.env._("valid until %s", certificate["valid_until"])
                        if certificate["valid_until"]
                        else Markup()
                    )
                    for certificate in standards["certificates"]
                ]
                content += Markup(": ") + Markup(", ").join(certificates)
            elif standards["unlocked_by"]:
                content += Markup(" · ") + escape(
                    self.env._(
                        "unlocked by %(person)s on %(day)s: %(reason)s",
                        person=standards["unlocked_by"],
                        day=standards["unlocked_at"],
                        reason=standards["unlock_reason"],
                    )
                )
            css = "text-danger fw-bold" if standards["accreditation"] == LOCKED else ""
            row(self.env._("Accreditation"), Markup("<span class='%s'>%s</span>") % (css, content))
        if standards["regulation_id"]:
            regulation = link("regulations", standards["regulation_id"], standards["regulation_code"])
            if standards["regulation_name"]:
                regulation += Markup(" · ") + escape(standards["regulation_name"])
            row(self.env._("Regulation"), regulation)
            if standards["comparison"]:
                shown = escape(standards["limit"] or self.env._("No limit for this sample type"))
                if standards["limit_clause"]:
                    shown += Markup(" · ") + link(
                        "regulations", standards["regulation_id"], self.env._("Clause %s", standards["limit_clause"])
                    )
                row(self.env._("Limit"), shown)
            else:
                row(self.env._("Limit"), escape(self.env._("This parameter is not compared with the regulation")))
        else:
            row(self.env._("Regulation"), escape(self.env._("None requested for this sample")))
        if standards["lod"] or standards["loq"]:
            row(self.env._("LOD / LOQ"), escape(f"{standards['lod'] or '–'} / {standards['loq'] or '–'}"))
        if not rows:
            return Markup()
        markup = Markup("<table class='table table-sm table-borderless mb-1'><tbody>%s</tbody></table>") % Markup(
            ""
        ).join(rows)
        if standards["warnings"]:
            markup += Markup(
                "<div class='alert alert-warning py-2 mb-0' role='alert'><ul class='mb-0 ps-3'>%s</ul></div>"
            ) % (Markup("").join(Markup("<li>%s</li>") % warning for warning in standards["warnings"]))
        return markup
