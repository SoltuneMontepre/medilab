"""Draws the logical ERD overview: the entities and lines of the conceptual ERD overview, at the same grid positions,
each entity with the key columns of the table that holds it, read from the Keys table of readme.md."""
import argparse
import json
import math
import re
import subprocess
import sys
from html import escape
from pathlib import Path
from xml.sax.saxutils import quoteattr

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "erd-diagram"))
import erd_diagram as erd  # noqa: E402

README = HERE / "readme.md"
DRAWIO = HERE / "overview.drawio"
SVG = HERE / "overview.svg"
TITLE = "Logical ERD — Overview"
PITCH = erd.PITCH
# Free tracks between neighbouring columns and rows, as between the boxes of the conceptual overview
GAP_I, GAP_J = 10, 10
HEAD_J = 3  # tracks of a box's header: English name, Vietnamese name, table
COPY_J = 2 * erd.BOX_HALF_J  # tracks of a dashed copy, which shows its names only
MONO = "Courier New"
CHAR = 6.6  # width of a Courier New character at 11 px
PAD = 7  # space inside a box's border
KEY = re.compile(r"^(?P<mark>(?:PK|FK|UK\d*)(?:,(?:PK|FK|UK\d*))*) (?P<column>\w+)(?: → (?P<target>\w+))?$")


def read_keys(entities):
    """The table and key columns of every entity; stop when the Keys table and the conceptual entities differ."""
    keys = {}
    for name, table, rows, cells in erd.table_rows(README.read_text(encoding="utf-8"), "### Keys"):
        parsed = [KEY.match(cell.strip()) for cell in cells.split(";")]
        if name not in entities or name in keys or not all(parsed):
            sys.exit(f"Keys: bad or duplicate row {name}")
        keys[name] = {"table": table, "rows": rows, "keys": [match.groupdict() for match in parsed]}
    if set(keys) != set(entities):
        sys.exit(f"Keys: no row for {sorted(set(entities) - set(keys))}")
    return keys


def key_text(key, width):
    """One key row as plain text: its marks padded to the width of the box's widest marks, column and target."""
    return f"{key['mark']:<{width}} {key['column']}" + (f" → {key['target']}" if key["target"] else "")


def table_label(entry):
    return entry["table"] + (f" ({entry['rows']})" if entry["rows"] else "")


def box_size(name, node, entry):
    """Width and height of a box in tracks, from its names and key rows."""
    english = name.split("#")[0]
    width = max(len(english) * 7.6, len(node["vi"]) * 5.4)
    if node["dashed"]:
        return math.ceil((width + 2 * PAD) / PITCH), COPY_J
    marks = max(len(key["mark"]) for key in entry["keys"])
    width = max(width, len(table_label(entry)) * 6.0, *(len(key_text(key, marks)) * CHAR for key in entry["keys"]))
    return math.ceil((width + 2 * PAD) / PITCH), HEAD_J + len(entry["keys"]) + 1


def geometry(nodes, positions, keys):
    """Boxes in tracks (i0, i1, j0, j1) and the size of the lattice. Each column is as wide as its widest box and each
    row as high as its highest one, with the same free tracks between them; a box is centred in its column and
    stands at the top of its row."""
    sizes = {name: box_size(name, node, keys[name.split("#")[0]]) for name, node in nodes.items()}
    columns = max(column for column, _ in positions.values()) + 1
    rows = max(row for _, row in positions.values()) + 1
    widths = [max((sizes[n][0] for n, (c, _) in positions.items() if c == column), default=GAP_I)
              for column in range(columns)]
    heights = [max((sizes[n][1] for n, (_, r) in positions.items() if r == row), default=GAP_J) for row in range(rows)]
    lefts = [erd.RIM + sum(widths[:column]) + column * GAP_I for column in range(columns)]
    tops = [erd.RIM + sum(heights[:row]) + row * GAP_J for row in range(rows)]
    boxes = {}
    for name, (column, row) in positions.items():
        width, height = sizes[name]
        i0 = lefts[column] + (widths[column] - width) // 2
        boxes[name] = (i0, i0 + width, tops[row], tops[row] + height)
    shape = (tops[-1] + heights[-1] + erd.RIM + 1, lefts[-1] + widths[-1] + erd.RIM + 1)
    return boxes, shape


class Router(erd.Router):
    """The conceptual ERD's router on boxes of their own sizes instead of equal grid cells."""

    def __init__(self, boxes, shape, positions, np, rules):
        self.np = np
        self.rules = rules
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
        self.grids_h = (self.blocked, self.horizontal, self.vertical, self.beside_h, self.ends)
        self.grids_v = (self.blocked, self.vertical, self.horizontal, self.beside_v, self.ends)
        self.sums_h = np.zeros((len(self.grids_h), shape[0], shape[1] + 1), int)
        self.sums_v = np.zeros((len(self.grids_v), shape[0] + 1, shape[1]), int)
        self.refresh(slice(None), slice(None))


def box_label(name, node, entry):
    """HTML of a box: its names and table over a rule, then one row per key column with the primary key underlined."""
    english = escape(name.split("#")[0])
    names = (f'<div style="font-size:14px;line-height:16px;">{english}</div>'
             f'<div style="font-size:10px;line-height:11px;font-style:italic;">{escape(node["vi"])}</div>')
    if node["dashed"]:
        return names
    marks = max(len(key["mark"]) for key in entry["keys"])
    rows = []
    for key in entry["keys"]:
        column = escape(key["column"])
        if "PK" in key["mark"].split(","):
            column = f"<u>{column}</u>"
        target = f' <i>→ {escape(key["target"])}</i>' if key["target"] else ""
        rows.append(f'{escape(key["mark"]).ljust(marks).replace(" ", "&nbsp;")}&nbsp;{column}{target}')
    return (f'<div style="height:{HEAD_J * PITCH - 1}px;box-sizing:border-box;padding-top:2px;text-align:center;'
            f'border-bottom:1px solid #000000;">{names}<div style="font-size:10px;line-height:11px;font-family:{MONO};">'
            f'{escape(table_label(entry))}</div></div>'
            f'<div style="padding:{PITCH // 2}px {PAD}px 0 {PAD}px;text-align:left;font-family:{MONO};font-size:11px;'
            f'line-height:{PITCH}px;white-space:nowrap;">{"<br>".join(rows)}</div>')


def page_xml(nodes, lines, positions, keys, np):
    """The draw.io page of the overview and its measured quality."""
    boxes_t, shape = geometry(nodes, positions, keys)
    router = Router(boxes_t, shape, positions, np, erd.RULES[erd.OVERVIEW])
    routed = router.route_all(lines)
    quality = router.quality(routed)
    boxes = {name: (i0 * PITCH, j0 * PITCH, (i1 - i0) * PITCH, (j1 - j0) * PITCH)
             for name, (i0, i1, j0, j1) in boxes_t.items()}
    paths = [[(i * PITCH, j * PITCH) for i, j in path] for path in routed]
    labels = erd.place_labels(lines, paths, boxes)
    left = min(x for x, _, _, _ in boxes.values())
    top = min(y for _, y, _, _ in boxes.values())
    right = max(x + width for x, _, width, _ in boxes.values())
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>',
             f'<mxCell id="title" value={quoteattr(TITLE)} style="text;html=1;fontFamily=Arial;fontSize=22;fontStyle=1;'
             f'align=center;verticalAlign=middle;" vertex="1" parent="1"><mxGeometry x="{(left + right) / 2 - 200}" '
             f'y="{top - (erd.RIM + 4) * PITCH}" width="400" height="30" as="geometry"/></mxCell>']
    for name, node in nodes.items():
        x, y, width, height = boxes[name]
        style = (f"rounded=0;whiteSpace=wrap;html=1;overflow=fill;fillColor={erd.FILL};strokeColor={erd.LINE};"
                 f"fontFamily=Arial;fontColor=#000000;spacing=0;"
                 + ("dashed=1;dashPattern=5 2;align=center;verticalAlign=middle;" if node["dashed"]
                    else "align=left;verticalAlign=top;"))
        label = box_label(name, node, keys[name.split("#")[0]])
        cells.append(f'<mxCell id={quoteattr(name)} value={quoteattr(label)} style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{width}" height="{height}" as="geometry"/></mxCell>')
    for i, (line, path) in enumerate(zip(lines, paths)):
        identifier = f"line-{line['number']}-{i}"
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
            cells.append(f'<mxCell id="{identifier}-label" value={quoteattr("<br>".join(text))} '
                         f'style="edgeLabel;html=1;align=center;verticalAlign=middle;fontFamily=Arial;fontSize=11;'
                         f'labelBackgroundColor={erd.FILL};" vertex="1" connectable="0" parent="{identifier}">'
                         f'<mxGeometry x="{2 * fraction - 1:.4f}" relative="1" as="geometry">'
                         f'<mxPoint y="{lift:.0f}" as="offset"/></mxGeometry></mxCell>')
    xml = (f'<diagram id="{erd.OVERVIEW}" name="Overview"><mxGraphModel grid="0" page="0"><root>{"".join(cells)}'
           f'</root></mxGraphModel></diagram>')
    return xml, quality, sum(1 for _, _, faults, _ in labels.values() if faults)


def main():
    """Read the conceptual model, its overview positions and the keys, write overview.drawio and export it."""
    import numpy as np

    parser = argparse.ArgumentParser()
    parser.add_argument("--drawio", default="drawio", help="draw.io desktop executable, which exports the diagram")
    parser.add_argument("--no-export", action="store_true", help="write overview.drawio only")
    args = parser.parse_args()
    entities, relationships = erd.read_model()
    nodes, lines = erd.overview_diagram(entities, relationships)
    positions = json.loads(erd.LAYOUT.read_text(encoding="utf-8"))[erd.OVERVIEW]
    if set(positions) != set(nodes):
        sys.exit("layout.json of the conceptual ERD does not match its tables")
    keys = read_keys(entities)
    page, quality, overlaps = page_xml(nodes, lines, positions, keys, np)
    DRAWIO.write_text(f"<mxfile>{page}</mxfile>\n", encoding="utf-8", newline="\n")
    print(f"{len(nodes)} boxes, {len(lines)} lines, {quality.crossings} crossings, {quality.ends} at the end of a "
          f"line, {quality.close} pairs one track apart, {quality.through} lines through boxes, at most "
          f"{quality.bends} bends, {overlaps} verbs over something")
    if args.no_export:
        return
    subprocess.run([args.drawio, "-x", "-f", "svg", "--border", str(erd.MARGIN), "-o", str(SVG), str(DRAWIO)],
                   check=True, capture_output=True)
    # draw.io gives the exported SVG a random id; a fixed one keeps a regenerated file unchanged
    SVG.write_text(re.sub(r"ge-svg-[\w-]+", "ge-svg-overview", SVG.read_text(encoding="utf-8")), encoding="utf-8",
                   newline="\n")


if __name__ == "__main__":
    main()
