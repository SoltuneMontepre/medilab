"""Draw the MediLab physical ERD in crow's foot notation from the Tables table of readme.md next to this script.

Writes physical-erd.drawio, one box per table with its key columns and one line per foreign key between two drawn
tables, with the tables at the grid positions saved in layout.json, then exports it to physical-erd.svg with draw.io.
Run: uv run --no-project --with numpy python docs/reports/database-diagram/physical_erd.py --drawio <draw.io executable>
[--relayout] [--improve] [--seeds N] [--workers N] [--minutes N] [--rounds N]
--relayout searches new positions by simulated annealing, --improve refines the saved ones.
"""
import argparse
import json
import math
import os
import random
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from html import escape
from itertools import pairwise
from pathlib import Path
from xml.sax.saxutils import quoteattr

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "erd-diagram"))
import erd_diagram as erd  # noqa: E402

README = HERE / "readme.md"
LAYOUT = HERE / "layout.json"
DRAWIO = HERE / "physical-erd.drawio"
SVG = HERE / "physical-erd.svg"
TITLE = "Physical ERD"
PITCH = erd.PITCH
RULES = erd.RULES[erd.OVERVIEW]
AREAS = [title for title, _ in erd.AREAS]
GRID = (11, 9)  # columns and rows a new placement starts on
GAP_I, GAP_J = 10, 10  # free tracks between neighbouring columns and rows
HEAD_J = 2  # tracks of a box's header, the table name
MONO = "Courier New"
CHAR = 6.6  # width of a Courier New character at 11 px
PAD = 7  # space inside a box's border
COST_AREA = 0.5  # a placement pays this for each cell between a table and the middle of its area
KEY = re.compile(r"^(?P<mark>(?:PK|FK|UK\d*|REF)(?:,(?:PK|FK|UK\d*))*) (?P<column>\w+)(?P<null>\?)?"
                 r"(?: → (?P<target>\w+))?$")


def read_tables():
    """The area and key columns of every table; stop on a row that is not written as the readme says."""
    tables = {}
    for name, area, cells in erd.table_rows(README.read_text(encoding="utf-8"), "## Tables"):
        parsed = [KEY.match(cell.strip()) for cell in cells.split(";")]
        if name in tables or area not in AREAS or not all(parsed):
            sys.exit(f"Tables: bad or duplicate row {name}")
        keys = [{**match.groupdict(), "marks": match["mark"].split(",")} for match in parsed]
        if not any("PK" in key["marks"] for key in keys) or any(("FK" in key["marks"]) != bool(key["target"])
                                                                 for key in keys):
            sys.exit(f"Tables: {name} needs a primary key, and a table after each foreign key and no other key")
        tables[name] = {"area": area, "keys": keys}
    return tables


def lines_of(tables):
    """One line per foreign key that points to a drawn table, from that table to the table holding the key. The
    referenced end is exactly one, or zero or one when the key may be empty; the holding end is zero or many, or zero
    or one when the key is unique on its own. A line is named after its column when its two tables are joined more
    than once or are the same table."""
    found = [(key["target"], name, key, sum("PK" in k["marks"] for k in table["keys"]))
             for name, table in tables.items() for key in table["keys"] if key["target"] in tables]
    joined = Counter(frozenset((a, b)) for a, b, _, _ in found)
    lines = []
    for number, (a, b, key, primary) in enumerate(found, 1):
        alone = "UK" in key["marks"] or ("PK" in key["marks"] and primary == 1)
        lines.append({"a": a, "card_a": "0..1" if key["null"] else "1", "b": b, "card_b": "0..1" if alone else "0..*",
                      "label": key["column"].replace("_", " ") if a == b or joined[frozenset((a, b))] > 1 else "",
                      "number": number})
    return lines


def key_text(key, width):
    """One key row as plain text: its marks padded to the width of the box's widest marks, column and target."""
    return (f"{key['mark']:<{width}} {key['column']}{key['null'] or ''}"
            + (f" → {key['target']}" if key["target"] else ""))


def box_size(name, table, degree):
    """Width and height of a box in tracks, from its name and key rows; a table with many lines is made high enough
    to give each of them a point of its border."""
    marks = max(len(key["mark"]) for key in table["keys"])
    width = max(len(name) * 8.2, *(len(key_text(key, marks)) * CHAR for key in table["keys"]))
    width = math.ceil((width + 2 * PAD) / PITCH)
    height = HEAD_J + len(table["keys"]) + 1
    return width, max(height, math.ceil((1.5 * degree - width) / 2) + 1)


def geometry(tables, lines, positions):
    """Boxes in tracks (i0, i1, j0, j1) and the size of the lattice. Each column is as wide as its widest box and each
    row as high as its highest one; a box is centred in its column and stands at the top of its row."""
    degree = Counter(name for line in lines for name in (line["a"], line["b"]))
    sizes = {name: box_size(name, table, degree[name]) for name, table in tables.items()}
    columns = max(column for column, _ in positions.values()) + 1
    rows = max(row for _, row in positions.values()) + 1
    widths = [max((sizes[n][0] for n, (c, _) in positions.items() if c == column), default=0)
              for column in range(columns)]
    heights = [max((sizes[n][1] for n, (_, r) in positions.items() if r == row), default=0) for row in range(rows)]
    lefts = [erd.RIM + sum(widths[:column]) + column * GAP_I for column in range(columns)]
    tops = [erd.RIM + sum(heights[:row]) + row * GAP_J for row in range(rows)]
    boxes = {}
    for name, (column, row) in positions.items():
        width, height = sizes[name]
        i0 = lefts[column] + (widths[column] - width) // 2
        boxes[name] = (i0, i0 + width, tops[row], tops[row] + height)
    return boxes, (tops[-1] + heights[-1] + erd.RIM + 1, lefts[-1] + widths[-1] + erd.RIM + 1)


class Router(erd.Router):
    """The conceptual ERD's router on boxes of their own sizes instead of equal grid cells."""

    def __init__(self, boxes, shape, positions, np):
        self.np = np
        self.rules = RULES
        self.boxes = boxes
        self.blocked = np.zeros(shape, int)
        for i0, i1, j0, j1 in boxes.values():
            self.blocked[j0:j1 + 1, i0:i1 + 1] = 1
        self.positions = positions
        self.horizontal = np.zeros(shape, int)
        self.vertical = np.zeros(shape, int)
        self.ends = np.zeros(shape, int)
        self.beside_h = np.zeros(shape, int)
        self.beside_v = np.zeros(shape, int)
        self.all_i = np.arange(shape[1])
        self.all_j = np.arange(shape[0])
        self.paths = {}
        self.loops = Counter()
        self.grids_h = (self.blocked, self.horizontal, self.vertical, self.beside_h, self.ends)
        self.grids_v = (self.blocked, self.vertical, self.horizontal, self.beside_v, self.ends)
        self.sums_h = np.zeros((len(self.grids_h), shape[0], shape[1] + 1), int)
        self.sums_v = np.zeros((len(self.grids_v), shape[0] + 1, shape[1]), int)
        self.refresh(slice(None), slice(None))

    def loop(self, name, lines):
        """Line of a table's foreign key to itself, around a corner of its box; each further one takes the next
        corner."""
        i0, i1, j0, j1 = self.boxes[name]
        sx, sy = ((1, -1), (-1, -1), (1, 1), (-1, 1))[self.loops[name] % 4]
        self.loops[name] += 1
        i_edge, j_edge = (i1 if sx > 0 else i0), (j1 if sy > 0 else j0)
        return [(i_edge - sx, j_edge), (i_edge - sx, j_edge + 2 * sy), (i_edge + 2 * sx, j_edge + 2 * sy),
                (i_edge + 2 * sx, j_edge - sy), (i_edge, j_edge - sy)]


def spread(tables, positions):
    """Cells between each table and the middle of its area, summed."""
    total = 0.0
    for area in AREAS:
        cells = [positions[name] for name, table in tables.items() if table["area"] == area]
        if cells:
            middle = [sum(cell[axis] for cell in cells) / len(cells) for axis in (0, 1)]
            total += sum(abs(cell[0] - middle[0]) + abs(cell[1] - middle[1]) for cell in cells)
    return total


def route(tables, lines, positions, np, passes=erd.ROUTE_PASSES):
    """The router of a placement with its lines routed, and their paths."""
    boxes, shape = geometry(tables, lines, positions)
    router = Router(boxes, shape, positions, np)
    return router, router.route_all(lines, passes)


def placement_cost(tables, lines):
    """Cost of a placement once its lines are routed, as the conceptual ERD weighs it, plus the spread of its areas;
    takes the arguments of the conceptual ERD's routed_cost, which its refining calls."""
    def cost(_nodes, _lines, positions, np, _rules, passes=erd.ROUTE_PASSES):
        router, paths = route(tables, lines, positions, np, passes)
        quality = router.quality(paths)
        length = sum(abs(i1 - i2) + abs(j1 - j2) for path in paths for (i1, j1), (i2, j2) in pairwise(path))
        return (quality.through * RULES.through + quality.ends * RULES.ends + quality.close * RULES.close
                + quality.crossings * RULES.crossing + length * RULES.pitch + spread(tables, positions) * COST_AREA)
    return cost


def anneal_run(seed, steps):
    """One simulated-annealing run from a random placement, with each line taken as straight from centre to centre;
    returns its routed cost and positions."""
    import numpy as np

    tables = read_tables()
    lines = lines_of(tables)
    columns, rows = GRID
    grid = erd.Grid({name: {"vi": ""} for name in tables}, lines, columns, np)
    rng = random.Random(seed)
    cells = np.array(rng.sample(range(columns * rows), len(grid.names)))

    def cost(cells):
        positions = {name: (int(cell) % columns, int(cell) // columns) for name, cell in zip(grid.names, cells)}
        return grid.cost(cells) + spread(tables, positions) * COST_AREA * erd.COST_CROSSING

    current = best = cost(cells)
    best_cells = cells.copy()
    temperature = 60.0
    cooling = 0.0008 ** (1 / steps)
    for _ in range(steps):
        i = rng.randrange(len(cells))
        target = rng.randrange(columns * rows)
        old = cells[i]
        occupant = np.where(cells == target)[0]
        cells[i] = target
        if len(occupant):
            cells[occupant[0]] = old
        new = cost(cells)
        if new <= current or rng.random() < math.exp((current - new) / temperature):
            current = new
            if new < best:
                best, best_cells = new, cells.copy()
        else:
            cells[i] = old
            if len(occupant):
                cells[occupant[0]] = target
        temperature = max(0.05, temperature * cooling)
    positions = {name: [int(cell) % columns, int(cell) // columns] for name, cell in zip(grid.names, best_cells)}
    return placement_cost(tables, lines)(None, None, positions, np, None), positions


def improve_run(seed, seconds, positions, heat):
    """One refining run from a placement, by the conceptual ERD's moves; returns its cost and the placement."""
    import numpy as np

    tables = read_tables()
    lines = lines_of(tables)
    erd.routed_cost = placement_cost(tables, lines)
    limits = (max(GRID[0], max(c for c, _ in positions.values()) + 1) + 1,
              max(GRID[1], max(r for _, r in positions.values()) + 1) + 1)
    positions = erd.refine(None, None, positions, random.Random(seed), seconds, np, None, heat, limits)
    return erd.routed_cost(None, None, positions, np, None), positions


def save(positions):
    """Save a placement without its empty rows and columns."""
    column_rank = {c: k for k, c in enumerate(sorted({c for c, _ in positions.values()}))}
    row_rank = {r: k for k, r in enumerate(sorted({r for _, r in positions.values()}))}
    packed = {name: [column_rank[c], row_rank[r]] for name, (c, r) in sorted(positions.items())}
    LAYOUT.write_text(json.dumps(packed, indent=1) + "\n", encoding="utf-8", newline="\n")
    return packed


def search(args, tables, lines, np):
    """Search new positions from several random starts, or refine the saved ones in rounds of parallel runs, each
    from the best placement found so far. Every improvement is saved at once."""
    cost = placement_cost(tables, lines)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        if args.relayout:
            found = sorted(pool.map(anneal_run, range(1, args.seeds + 1), [args.steps] * args.seeds),
                           key=lambda result: result[0])
            print(f"cost of each start {[round(score, 1) for score, _ in found]}", flush=True)
            positions = save(found[0][1])
        else:
            positions = json.loads(LAYOUT.read_text(encoding="utf-8"))
        best = cost(None, None, positions, np, None)
        for number in range(args.rounds if args.improve else 0):
            # Half the runs only climb; the others start hot enough to leave a local best
            runs = [(number * 1000 + index, args.minutes * 60, positions, 0.0 if index % 2 else 3.0)
                    for index in range(args.workers)]
            for score, candidate in pool.map(improve_run, *zip(*runs)):
                if score < best - 1e-9:
                    best, positions = score, save(candidate)
            router, paths = route(tables, lines, positions, np)
            print(f"round {number + 1}: cost {best:.1f}, {router.quality(paths)}", flush=True)


def box_label(name, table):
    """HTML of a box: the table name over a rule, then one row per key column with the primary key underlined."""
    marks = max(len(key["mark"]) for key in table["keys"])
    rows = []
    for key in table["keys"]:
        column = escape(key["column"])
        if "PK" in key["marks"]:
            column = f"<u>{column}</u>"
        target = f' <i>→ {escape(key["target"])}</i>' if key["target"] else ""
        rows.append(f'{escape(key["mark"]).ljust(marks).replace(" ", "&nbsp;")}&nbsp;{column}{key["null"] or ""}'
                    f'{target}')
    return (f'<div style="height:{HEAD_J * PITCH - 1}px;box-sizing:border-box;text-align:center;font-family:{MONO};'
            f'font-size:13px;font-weight:bold;line-height:{HEAD_J * PITCH - 2}px;border-bottom:1px solid #000000;">'
            f'{escape(name)}</div>'
            f'<div style="padding:{PITCH // 2}px {PAD}px 0 {PAD}px;text-align:left;font-family:{MONO};font-size:11px;'
            f'line-height:{PITCH}px;white-space:nowrap;">{"<br>".join(rows)}</div>')


def page_xml(tables, lines, positions, np):
    """The draw.io page and its measured quality. Lines stay attached to their tables and names to their lines."""
    router, routed = route(tables, lines, positions, np)
    quality = router.quality(routed)
    boxes = {name: (i0 * PITCH, j0 * PITCH, (i1 - i0) * PITCH, (j1 - j0) * PITCH)
             for name, (i0, i1, j0, j1) in router.boxes.items()}
    paths = [[(i * PITCH, j * PITCH) for i, j in path] for path in routed]
    labels = erd.place_labels(lines, paths, boxes)
    left = min(x for x, _, _, _ in boxes.values())
    top = min(y for _, y, _, _ in boxes.values())
    right = max(x + width for x, _, width, _ in boxes.values())
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>',
             f'<mxCell id="title" value={quoteattr(TITLE)} style="text;html=1;fontFamily=Arial;fontSize=22;fontStyle=1;'
             f'align=center;verticalAlign=middle;" vertex="1" parent="1"><mxGeometry x="{(left + right) / 2 - 200}" '
             f'y="{top - (erd.RIM + 4) * PITCH}" width="400" height="30" as="geometry"/></mxCell>']
    style = (f"rounded=0;whiteSpace=wrap;html=1;overflow=fill;fillColor={erd.FILL};strokeColor={erd.LINE};"
             f"fontFamily=Arial;fontColor=#000000;spacing=0;align=left;verticalAlign=top;")
    for name, table in tables.items():
        x, y, width, height = boxes[name]
        cells.append(f'<mxCell id={quoteattr(name)} value={quoteattr(box_label(name, table))} style="{style}" '
                     f'vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{width}" height="{height}" '
                     f'as="geometry"/></mxCell>')
    for i, (line, path) in enumerate(zip(lines, paths)):
        identifier = f"line-{line['number']}"
        # Both ends are pinned where the route meets its boxes
        anchors = ""
        for prefix, (px, py), name in (("exit", path[0], line["a"]), ("entry", path[-1], line["b"])):
            x, y, width, height = boxes[name]
            anchors += (f"{prefix}X={(px - x) / width:.4f};{prefix}Y={(py - y) / height:.4f};"
                        f"{prefix}Dx=0;{prefix}Dy=0;{prefix}Perimeter=0;")
        waypoints = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in path[1:-1])
        cells.append(f'<mxCell id="{identifier}" style="startArrow={erd.MARKERS[line["card_a"]]};'
                     f'endArrow={erd.MARKERS[line["card_b"]]};startFill=0;endFill=0;startSize=10;endSize=10;html=1;'
                     f'rounded=0;strokeColor={erd.LINE};jumpStyle=arc;jumpSize=6;{anchors}" edge="1" '
                     f'parent="1" source={quoteattr(line["a"])} '
                     f'target={quoteattr(line["b"])}><mxGeometry relative="1" as="geometry">'
                     + (f'<Array as="points">{waypoints}</Array>' if waypoints else "") + '</mxGeometry></mxCell>')
        if i in labels:
            fraction, lift, _faults, text = labels[i]
            # The column name was broken into lines between its words; its underscores come back
            value = "_<br>".join(part.replace(" ", "_") for part in text)
            cells.append(f'<mxCell id="{identifier}-label" value={quoteattr(value)} '
                         f'style="edgeLabel;html=1;align=center;verticalAlign=middle;fontFamily=Arial;fontSize=11;'
                         f'labelBackgroundColor={erd.FILL};" vertex="1" connectable="0" parent="{identifier}">'
                         f'<mxGeometry x="{2 * fraction - 1:.4f}" relative="1" as="geometry">'
                         f'<mxPoint y="{lift:.0f}" as="offset"/></mxGeometry></mxCell>')
    xml = (f'<diagram id="physical-erd" name="{TITLE}"><mxGraphModel grid="0" page="0"><root>{"".join(cells)}'
           f'</root></mxGraphModel></diagram>')
    return xml, quality, sum(1 for _, _, faults, _ in labels.values() if faults)


def main():
    """Read the tables, optionally search new positions, write physical-erd.drawio and export it."""
    import numpy as np

    parser = argparse.ArgumentParser()
    parser.add_argument("--drawio", default="drawio", help="draw.io desktop executable, which exports the diagram")
    parser.add_argument("--relayout", action="store_true", help="search new positions from random starts")
    parser.add_argument("--improve", action="store_true", help="refine the saved positions")
    parser.add_argument("--seeds", type=int, default=12)
    parser.add_argument("--steps", type=int, default=150000)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--minutes", type=float, default=10, help="time of one improving round")
    parser.add_argument("--rounds", type=int, default=4, help="improving rounds")
    parser.add_argument("--no-export", action="store_true", help="write physical-erd.drawio only")
    args = parser.parse_args()
    tables = read_tables()
    lines = lines_of(tables)
    if args.relayout or args.improve:
        search(args, tables, lines, np)
    positions = json.loads(LAYOUT.read_text(encoding="utf-8")) if LAYOUT.exists() else {}
    if set(positions) != set(tables):
        sys.exit("layout.json does not match the tables; run with --relayout")
    page, quality, overlaps = page_xml(tables, lines, positions, np)
    DRAWIO.write_text(f"<mxfile>{page}</mxfile>\n", encoding="utf-8", newline="\n")
    print(f"{len(tables)} tables, {len(lines)} lines, {quality.crossings} crossings, {quality.ends} at the end of a "
          f"line, {quality.close} pairs one track apart, {quality.through} lines through boxes, at most "
          f"{quality.bends} bends, {overlaps} names over something")
    if args.no_export:
        return
    subprocess.run([args.drawio, "-x", "-f", "svg", "--border", str(erd.MARGIN), "-o", str(SVG), str(DRAWIO)],
                   check=True, capture_output=True)
    # draw.io gives the exported SVG a random id; a fixed one keeps a regenerated file unchanged
    SVG.write_text(re.sub(r"ge-svg-[\w-]+", "ge-svg-physical-erd", SVG.read_text(encoding="utf-8")), encoding="utf-8",
                   newline="\n")


if __name__ == "__main__":
    main()
