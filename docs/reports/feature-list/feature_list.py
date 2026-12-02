"""Write the feature list workbook that accompanies BM04 from the tables of readme.md next to this script.

The workbook holds every feature in the columns of the mandatory features table in section 3 of BM04. The script also
checks the Demo scenarios table against the Features table, checks that business-flows.md lists the features each flow
owns, and writes the comparison with the previous version.
Run: uv run --with openpyxl python docs/reports/feature-list/feature_list.py
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import business_flows
import comparison
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

HERE = Path(__file__).resolve().parent
README = HERE / "readme.md"
BM04 = HERE.parent / "BM04_hoang"
VERSION = "v1.1"
PREVIOUS_VERSION = "v1.0"
OUTPUT = BM04 / f"SWP490_GFA26SE153_Feature_List_{VERSION}.xlsx"
PREVIOUS = BM04 / f"SWP490_GFA26SE153_Feature_List_{PREVIOUS_VERSION}.xlsx"
COMPARISON = f"SWP490_GFA26SE153_Feature_List_{PREVIOUS_VERSION}-vs-{VERSION}"
INDEX_COLUMNS = ["ID", "Feature", "Actor", "Workflow", "Mandatory", "Owner", "Demo scenarios"]
DEMO_SCENARIO_COLUMNS = [
    "ID",
    "Workflow",
    "Type",
    "Preconditions and data",
    "Main steps",
    "Expected result",
    "Presenter",
    "Features",
]
WORKBOOK_COLUMNS = {"ID": 7, "Feature": 34, "Actor": 26, "Acceptance criteria": 90, "Workflow": 11, "Owner": 22}
KINDS = ("Main", "Rule", "Exception")
ID_LINK = re.compile(r"\[(F-\d{2})\]\(#([\w-]+)\)")
DEMO_LINK = re.compile(r"\[(DS-\d{2}[a-z])\]\(#demo-scenarios\)")
HEADING = re.compile(r"### (F-\d{2}) (.+)")
CRITERION = re.compile(r"- TC-F(\d{2})-(\d{2}) (\w+): (.+)")
WORKFLOW = re.compile(r"WF-0[1-6]|SF-\d{2}|Every flow")
DEMO_WORKFLOW = re.compile(r"WF-0[1-6]")
DEMO_ID = re.compile(r"DS-(\d{2})[a-z]")
HEADER_FILL = "14233A"


@dataclass
class Feature:
    id: str
    name: str
    actor: str
    workflow: str
    mandatory: str
    owner: str
    demo_scenarios: list[str]
    anchor: str


@dataclass
class DemoScenario:
    id: str
    workflow: str
    kind: str
    presenter: str
    features: list[tuple[str, str]]


def slug(heading):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def section(lines, title):
    """The lines under the `## title` heading, up to the next `## ` heading."""
    start = lines.index(f"## {title}") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start:end]


def parse_demo_links(cell, errors, where):
    """Parse '[DS-xx](#demo-scenarios)' links from a Demo scenarios cell."""
    if not cell:
        return []
    links = DEMO_LINK.findall(cell)
    rebuilt = ", ".join(f"[{scenario_id}](#demo-scenarios)" for scenario_id in links)
    if rebuilt != cell:
        errors.append(f"{where} has invalid Demo scenarios cell: {cell}")
    return links


def check_table_header(rows, expected_columns, section_name, errors):
    """Verify a Markdown table's header and separator rows match the expected columns."""
    if len(rows) < 2:
        errors.append(f"{section_name} table is missing a header or separator row")
        return False
    header = [cell.strip() for cell in rows[0].strip("|").split("|")]
    if header != expected_columns:
        errors.append(f"{section_name} table columns are {header}, expected {expected_columns}")
        return False
    separator = [cell.strip() for cell in rows[1].strip("|").split("|")]
    if len(separator) != len(expected_columns) or any(not re.fullmatch(r":?-{3,}:?", cell) for cell in separator):
        errors.append(f"{section_name} table separator row does not match {len(expected_columns)} columns")
        return False
    return True


def read_index(lines, errors):
    """The features of the Features table, in table order."""
    rows = [line for line in section(lines, "Features") if line.startswith("|")]
    if not check_table_header(rows, INDEX_COLUMNS, "Features", errors):
        return []
    features = []
    for row in rows[2:]:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        link = ID_LINK.fullmatch(cells[0])
        if len(cells) != len(INDEX_COLUMNS) or not link:
            errors.append(f"Features row without {len(INDEX_COLUMNS)} cells and an ID link: {row}")
            continue
        demos = parse_demo_links(cells[6], errors, link.group(1))
        features.append(Feature(link.group(1), *cells[1:6], demos, anchor=link.group(2)))
    return features


def read_demo_scenarios(lines, errors):
    """The scenarios of the Demo scenarios table, in table order."""
    rows = [line for line in section(lines, "Demo scenarios") if line.startswith("|")]
    if not check_table_header(rows, DEMO_SCENARIO_COLUMNS, "Demo scenarios", errors):
        return []
    scenarios = []
    for row in rows[2:]:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        if len(cells) != len(DEMO_SCENARIO_COLUMNS):
            errors.append(f"Demo scenarios row without {len(DEMO_SCENARIO_COLUMNS)} cells: {row}")
            continue
        scenario_id, workflow, kind, preconditions, steps, expected, presenter, feat_cell = cells
        if not DEMO_ID.fullmatch(scenario_id):
            errors.append(f"Demo scenario ID '{scenario_id}' is not in the form DS-nna")
        if not DEMO_WORKFLOW.fullmatch(workflow):
            errors.append(f"{scenario_id} has workflow '{workflow}', expected WF-01..WF-06")
        if not all((kind, preconditions, steps, expected, presenter)):
            errors.append(f"{scenario_id} has an empty required column")
        links = ID_LINK.findall(feat_cell)
        rebuilt = ", ".join(f"[{fid}](#{anchor})" for fid, anchor in links)
        if not links or rebuilt != feat_cell:
            errors.append(f"{scenario_id} has invalid Features cell: {feat_cell}")
        scenarios.append(DemoScenario(scenario_id, workflow, kind, presenter, links))
    return scenarios


def read_criteria(lines, errors):
    """The heading name and the criteria of each feature of the Acceptance criteria section."""
    criteria = {}
    current = None
    for line in section(lines, "Acceptance criteria"):
        heading = HEADING.fullmatch(line)
        if heading:
            current = heading.group(1)
            if current in criteria:
                errors.append(f"{current} has two sections")
            criteria[current] = {"name": heading.group(2)}
        elif line.startswith("- "):
            match = CRITERION.fullmatch(line)
            if not current or not match:
                errors.append(f"Criterion not in the form '- TC-Fnn-0n Kind: text': {line}")
                continue
            number, index, kind, text = match.groups()
            expected = KINDS[len(criteria[current]) - 1] if len(criteria[current]) <= len(KINDS) else None
            if f"F-{number}" != current or kind != expected or int(index) != KINDS.index(kind) + 1:
                errors.append(f"{current}: expected TC-{current.replace('-', '')}-0n {expected}, found {line}")
            criteria[current][kind] = text
    return criteria


def check(features, criteria, errors):
    """Add an error for every inconsistency between the table and the sections."""
    ids = [feature.id for feature in features]
    if len(set(ids)) != len(ids) or ids != sorted(ids):
        errors.append("Feature IDs in the Features table are not unique and ascending")
    for feature in features:
        name = f"{feature.id} {feature.name}"
        if feature.anchor != slug(name):
            errors.append(f"{feature.id} links to #{feature.anchor}, its section is #{slug(name)}")
        if not WORKFLOW.fullmatch(feature.workflow):
            errors.append(f"{feature.id} has workflow '{feature.workflow}'")
        if feature.mandatory not in ("Yes", "No"):
            errors.append(f"{feature.id} has mandatory '{feature.mandatory}', expected Yes or No")
        if feature.mandatory == "Yes" and not feature.owner:
            errors.append(f"{feature.id} is mandatory and has no owner")
        found = criteria.get(feature.id)
        if not found:
            errors.append(f"{feature.id} has no section in Acceptance criteria")
            continue
        if found["name"] != feature.name:
            errors.append(f"{feature.id} is '{feature.name}' in the table and '{found['name']}' in its section")
        missing = [kind for kind in KINDS if kind not in found]
        if missing:
            errors.append(f"{feature.id} has no {', '.join(missing)} criterion")
    for extra in sorted(set(criteria) - set(ids)):
        errors.append(f"{extra} has a section but no row in the Features table")


def check_demo_scenarios(features, scenarios, errors):
    """Check Demo scenarios IDs, workflows, anchors and two-way links with Features."""
    anchors = {feature.id: feature.anchor for feature in features}
    scenario_ids = [scenario.id for scenario in scenarios]
    if len(set(scenario_ids)) != len(scenario_ids):
        errors.append("Scenario IDs in the Demo scenarios table are not unique")
    scenario_features = {}
    for scenario in scenarios:
        match = DEMO_ID.fullmatch(scenario.id)
        if match and scenario.workflow != f"WF-{match.group(1)}":
            errors.append(f"{scenario.id} has workflow {scenario.workflow}, expected WF-{match.group(1)}")
        fids = [fid for fid, _ in scenario.features]
        if fids != sorted(set(fids)):
            errors.append(f"{scenario.id} features are not unique and sorted: {fids}")
        for fid, anchor in scenario.features:
            if fid not in anchors:
                errors.append(f"{scenario.id} references unknown feature {fid}")
            elif anchors[fid] != anchor:
                errors.append(f"{scenario.id} links {fid} to #{anchor}, expected #{anchors[fid]}")
        scenario_features[scenario.id] = set(fids)

    known_scenarios = set(scenario_ids)
    for feature in features:
        if feature.demo_scenarios != sorted(set(feature.demo_scenarios)):
            errors.append(f"{feature.id} Demo scenarios are not unique and sorted: {feature.demo_scenarios}")
        for sid in feature.demo_scenarios:
            if sid not in known_scenarios:
                errors.append(f"{feature.id} references unknown demo scenario {sid}")
            elif feature.id not in scenario_features[sid]:
                errors.append(f"{feature.id} lists {sid}, but {sid} does not list {feature.id}")
        for sid, fids in scenario_features.items():
            if feature.id in fids and sid not in feature.demo_scenarios:
                errors.append(f"{sid} lists {feature.id}, but {feature.id} does not list {sid}")


def workbook_rows(features, criteria):
    """Each feature in the columns of the workbook."""
    rows = []
    for feature in features:
        acceptance = " ".join(f"{kind}: {criteria[feature.id][kind]}" for kind in KINDS)
        rows.append((feature.id, feature.name, feature.actor, acceptance, feature.workflow, feature.owner or None))
    return rows


def write(rows):
    """Write the workbook, styled like the one submitted with BM04."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Features"
    sheet.append(list(WORKBOOK_COLUMNS))
    for row in rows:
        sheet.append(list(row))
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=HEADER_FILL)
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for column, width in zip("ABCDEF", WORKBOOK_COLUMNS.values()):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    book.save(OUTPUT)


def main():
    lines = README.read_text(encoding="utf-8").splitlines()
    errors = []
    features = read_index(lines, errors)
    scenarios = read_demo_scenarios(lines, errors)
    criteria = read_criteria(lines, errors)
    check(features, criteria, errors)
    check_demo_scenarios(features, scenarios, errors)
    business_flows.check(features, errors)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)
    rows = workbook_rows(features, criteria)
    write(rows)
    print(f"Wrote {len(features)} features to {OUTPUT.relative_to(HERE.parents[2]).as_posix()}")
    compared = comparison.write(
        PREVIOUS,
        rows,
        (PREVIOUS_VERSION, VERSION),
        BM04 / f"{COMPARISON}.xlsx",
        BM04 / f"{COMPARISON}.pdf",
    )
    changed = sum(change is not None for _, change in compared)
    print(f"Wrote the comparison with {PREVIOUS_VERSION}: {changed} features changed")


if __name__ == "__main__":
    main()
