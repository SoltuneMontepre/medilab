from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MEASUREMENT_UNIT,
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_LIMIT, MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import KIND_SAMPLE_TYPE, KIND_SCOPE_LINE
from odoo.addons.sol_onboarding.services.scope_limit import LOD, LOQ, LimitSegment, read_limit, unit_key

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_staged_record as OnboardingStagedRecordLimitsBase
else:
    OnboardingStagedRecordLimitsBase = object

# What a scope line's parameters are, whose change rebuilds its limit rows.
PARAMETER_FIELDS = {"parameter_record_ids", "extra_parameter_ids"}


def _labels(segment: LimitSegment) -> set[str]:
    return {segment.label_en.lower(), segment.label_vi.lower()} - {""}


# Bản Ghi Chờ Duyệt: the unit, LOD and LOQ a scope line's limit gives each of its parameters.
class OnboardingStagedRecordLimits(models.Model, OnboardingStagedRecordLimitsBase):
    _inherit = MODEL_ONBOARDING_STAGED_RECORD

    if not TYPE_CHECKING:
        # Unit, LOD and LOQ of each parameter of a scope line.
        limit_ids = fields.One2many(MODEL_ONBOARDING_STAGED_LIMIT, "line_id", string="Limits")
        # Unit of the limit rows of a scope line that have none.
        unit_id = fields.Many2one(MODEL_MEASUREMENT_UNIT, string="Unit", domain=[("active", "=", True)])

    def write(self, vals):
        result = super().write(vals)
        if PARAMETER_FIELDS & set(vals):
            self._rebuild_limits()
        return result

    def _line_parameter_names(self) -> list[tuple[str, str]]:
        """The English and Vietnamese names of a scope line's live staged parameters and picked parameters, once each."""
        self.ensure_one()
        names = [
            (values.get("name") or "", values.get("name_vi") or "")
            for values in (record._effective_values() for record in self._live_parameter_records())
        ]
        names += [
            (parameter.with_context(lang="en_US").name, parameter.with_context(lang="vi_VN").name)
            for parameter in self.extra_parameter_ids
        ]
        unique = {}
        for name_en, name_vi in names:
            if name_en:
                unique.setdefault(name_en.lower(), (name_en, name_vi))
        return list(unique.values())

    def _rebuild_limits(self) -> None:
        """Give each parameter of the scope lines a limit row read from the line's limit. Edited rows are kept, and a
        parameter with one gets no other; the other rows are read again."""
        units = {}
        for unit in self.env[MODEL_MEASUREMENT_UNIT].search([], order="id"):
            units.setdefault(unit_key(unit.name), unit)
        rows = self.env[MODEL_ONBOARDING_STAGED_LIMIT].with_context(onboarding_rebuild=True)
        for line in self.filtered(lambda record: record.kind == KIND_SCOPE_LINE):
            edited = {(row.parameter_name or "").lower() for row in line.limit_ids if row.edited}
            line.limit_ids.filtered(lambda row: not row.edited).with_context(onboarding_rebuild=True).unlink()
            segments = read_limit(line._effective_values().get("limit") or "")
            materials = line._material_names()
            rows.create(
                [
                    line._limit_row(name_en, name_vi, segments, materials, units)
                    for name_en, name_vi in line._line_parameter_names()
                    if name_en.lower() not in edited
                ]
            )

    def _material_names(self) -> set[str]:
        """The folded English and Vietnamese names of the staged sample type of a scope line's material."""
        key = self._effective_values().get("sample_type_key")
        sample_type = self._resolve_need(KIND_SAMPLE_TYPE, key) if key else self.browse()
        values = sample_type._effective_values() if sample_type else {}
        return {(values.get("name") or "").lower(), (values.get("name_vi") or "").lower()} - {""}

    def _limit_row(self, name_en, name_vi, segments, materials, units) -> dict:
        """The values of a parameter's limit row: the segments labelled with its name, then those for every parameter,
        which are the ones for each compound, the ones labelled with the line's material, and a limit's only segment,
        whatever its label, since the row gives it for this line."""
        names = {name_en.lower(), name_vi.lower()} - {""}
        own = [segment for segment in segments if _labels(segment) & names]
        shared = [segment for segment in segments if segment.each or _labels(segment) & materials or len(segments) == 1]
        row = {"line_id": self.id, "parameter_name": name_en, "unit_text": False, "lod": False, "loq": False}
        for segment in own + shared:
            row["unit_text"] = row["unit_text"] or segment.unit
            if segment.kind in (LOD, LOQ) and row[segment.kind] is False:
                row[segment.kind] = segment.value
        row["unit_id"] = units.get(unit_key(row["unit_text"]), self.env[MODEL_MEASUREMENT_UNIT]).id
        return row

    def _carry_edited_limits(self, old) -> None:
        """Give the scope line that supersedes the old ones their edited limit rows, one per parameter."""
        names = {(row.parameter_name or "").lower() for row in self.limit_ids}
        for row in old.limit_ids.filtered("edited"):
            if (row.parameter_name or "").lower() not in names:
                names.add((row.parameter_name or "").lower())
                row.copy({"line_id": self.id})

    def _in_house_way(self, parameter, method):
        """The active way of testing a department of the laboratory tests the parameter with the method by."""
        return self.env[MODEL_PARAMETER_METHOD].search(
            [("parameter_id", "=", parameter.id), ("method_id", "=", method.id), ("subcontractor_id", "=", False)],
            limit=1,
        )

    def _misses_department(self) -> bool:
        """True when accepting the scope line creates a way of testing and the line has no department: a staged
        method or parameter that is no Laboratory record yet, or a parameter not tested in-house by the method."""
        self.ensure_one()
        if self.department_id:
            return False
        method, _sample_type, parameters = self._line_needs()
        if not method.record_id or not all(parameters.mapped("record_id")):
            return True
        lab_method = self.env[MODEL_TESTING_METHOD].browse(method.record_id)
        lab_parameters = (
            self.env[MODEL_TEST_PARAMETER].browse(parameters.mapped("record_id")) | self.extra_parameter_ids
        )
        return any(not self._in_house_way(parameter, lab_method) for parameter in lab_parameters)

    def _misses_way_values(self) -> bool:
        """True when a scope line misses the department, or a parameter misses its unit with the line having none."""
        self.ensure_one()
        rows = {(row.parameter_name or "").lower(): row for row in self.limit_ids}
        unitless = not self.unit_id and any(
            not (rows.get(name_en.lower()) and rows[name_en.lower()].unit_id)
            for name_en, _name_vi in self._line_parameter_names()
        )
        return unitless or self._misses_department()

    def _parameter_rows(self, parameters) -> dict:
        """The limit row of each Laboratory parameter of an accepted scope line, by the name it was staged or picked
        with; a parameter without one is left out."""
        rows = {(row.parameter_name or "").lower(): row for row in self.limit_ids}
        names: dict[int | bool, str] = {
            record.record_id: record._effective_values().get("name") or "" for record in self._live_parameter_records()
        }
        for parameter in self.extra_parameter_ids:
            names.setdefault(parameter.id, parameter.with_context(lang="en_US").name)
        return {
            parameter: rows[names[parameter.id].lower()]
            for parameter in parameters
            if names.get(parameter.id, "").lower() in rows
        }

    def _accept_line_ways(self, parameters, method, sample_types) -> None:
        """Give each Laboratory parameter of an accepted scope line its in-house way of testing by the method, created
        in the line's department when it has none, and that way its applicability to each sample type, created with the
        unit, LOD and LOQ of the parameter's limit row when it has none. The unit is the row's, else the line's. A new
        applicability is the default when the parameter has none for the sample type."""
        self.ensure_one()
        rows = self._parameter_rows(parameters)
        applicabilities = self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE]
        empty_row = self.env[MODEL_ONBOARDING_STAGED_LIMIT]
        for parameter in parameters:
            way = self._in_house_way(parameter, method)
            if not way:
                if not self.department_id:
                    raise UserError(
                        self.env._(
                            "%(record)s needs these values first: %(values)s.",
                            record=self._describe(),
                            values=self._fields["department_id"]._description_string(self.env),
                        )
                    )
                way = self.env[MODEL_PARAMETER_METHOD].create(
                    {"parameter_id": parameter.id, "method_id": method.id, "department_id": self.department_id.id}
                )
            row = rows.get(parameter, empty_row)
            for sample_type in sample_types:
                if applicabilities.search_count(
                    [("parameter_method_id", "=", way.id), ("sample_type_id", "=", sample_type.id)], limit=1
                ):
                    continue
                unit = row.unit_id or self.unit_id
                if not unit:
                    raise UserError(
                        self.env._(
                            "Pick the unit of %(parameter)s on %(line)s.",
                            parameter=parameter.name,
                            line=self._describe(),
                        )
                    )
                has_default = applicabilities.search_count(
                    [
                        ("parameter_id", "=", parameter.id),
                        ("sample_type_id", "=", sample_type.id),
                        ("is_default", "=", True),
                    ],
                    limit=1,
                )
                applicabilities.create(
                    {
                        "parameter_method_id": way.id,
                        "sample_type_id": sample_type.id,
                        "unit_id": unit.id,
                        "lod": row.lod,
                        "loq": row.loq,
                        "is_default": not has_default,
                    }
                )
