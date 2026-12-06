"""Draw the MediLab conceptual ERD in crow's foot notation from the tables of readme.md next to this script.

Writes conceptual.drawio, one page for the overview and one per area, with the entities at the grid positions saved in
layout.json and every line routed horizontally and vertically, then exports each page to SVG and all pages to
conceptual-erd.pdf with draw.io.
Run: uv run --no-project --with numpy python docs/reports/erd-diagram/erd_diagram.py --drawio <draw.io executable>
[--relayout [PAGE ...]] [--improve PAGE ...] [--seeds N] [--workers N] [--minutes N] [--patience N]
--relayout and --improve also need networkx and scipy. --relayout searches new positions by simulated annealing,
--improve refines the saved ones.
"""

import argparse
import json
import math
import os
import random
import re
import subprocess
import sys
import textwrap
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations, pairwise
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import quoteattr

HERE = Path(__file__).resolve().parent
README = HERE / "readme.md"
LAYOUT = HERE / "layout.json"
DRAWIO = HERE / "conceptual.drawio"
OVERVIEW = "overview"
AREAS = [
    ("Catalog", "catalog"),
    ("Resources", "resources"),
    ("Scheduling", "scheduling"),
    ("Testing", "testing"),
    ("Approval", "approval"),
    ("Sales", "sales"),
    ("Finance", "finance"),
]
HUBS = {"Signature", "ChangeRequest"}  # drawn in the overview as a copy next to each other area that uses them
CARDINALITIES = {"1": (1, False), "0..1": (0, False), "0..*": (0, True), "1..*": (1, True)}
MARKERS = {"1": "ERmandOne", "0..1": "ERzeroToOne", "0..*": "ERzeroToMany", "1..*": "ERoneToMany"}
KINDS = {"Strong", "Weak", "Composite"}
OVERVIEW_GRID = (13, 9)
# Lines run on a lattice of tracks one pitch apart; boxes and grid cells are whole numbers of pitches
PITCH = 14
CELL_I, CELL_J = 26, 14
BOX_HALF_J = 2
RIM = 6  # free tracks around the outermost boxes
CELL_W, CELL_H = CELL_I * PITCH, CELL_J * PITCH
LINE = "#000000"
FILL = "#FFFFFF"
MARGIN = 30  # white space around every exported diagram
MARKER = 20  # length of a crow's foot symbol, which a verb must leave free
# Weights of a placement: a crossing, a line through a box, and a line between two rows and two columns
COST_CROSSING, COST_THROUGH, COST_OBLIQUE = 10, 60, 3
ROUTE_PASSES = 3
END = 2  # tracks out of a box, the length of a crow's foot symbol, that no other line may cross


class Rules(NamedTuple):
    """Weights of a page's routes and placement. A route pays for a track point inside a box, shared with a parallel
    line, crossed by another line, beside a parallel line one track away, or within the end of another line; for a
    bend, a pitch of length and a pitch between its end and the middle of its side of the box. A placement pays for a
    line through a box, a pair of lines crossing at the end of one, a pair running one track apart, a crossing and a
    pitch of length."""
    blocked: float = 5000
    overlap: float = 1000
    cross: float = 100
    beside: float = 0
    at_end: float = 0
    bend: float = 4
    length: float = 0.1
    port: float = 0.3
    through: float = 50
    ends: float = 0
    close: float = 0
    crossing: float = 1
    pitch: float = 0.0005


# The overview keeps the ends of lines clear and parallel lines two tracks apart, and gives up a crossing rather than
# take a detour longer than 20 pitches
RULES = {OVERVIEW: Rules(beside=300, at_end=1000, bend=20, length=5, port=3, through=500, ends=50, close=20,
                         pitch=0.05)}


class Quality(NamedTuple):
    """What is measured on a routed page."""
    crossings: int
    through: int
    bends: int
    ends: int
    close: int


def table_rows(text, heading):
    """Return the cells of the first Markdown table after a heading, without its header and separator."""
    lines = text.split(heading + "\n", 1)[1].splitlines()
    rows = []
    for line in lines:
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
        elif rows:
            break
    return rows[2:]


def read_model():
    """Read and check the Entities and Relationships tables; stop on the first inconsistency.

    A relationship named after a composite entity is that entity's link of the entities it combines. A weak entity
    has exactly one supporting relationship, in which it has exactly one owner. Any other relationship has two ends.
    """
    text = README.read_text(encoding="utf-8")
    areas = {title for title, _ in AREAS}
    entities = {}
    for name, vietnamese, area, kind, identified_by, _step, _source in table_rows(text, "## Entities"):
        if area not in areas or name in entities or kind not in KINDS:
            sys.exit(f"Entities: bad or duplicate row {name}")
        owners = [] if kind == "Strong" else [part.strip() for part in identified_by.split("+")]
        entities[name] = {"vi": vietnamese, "area": area, "kind": kind, "by": owners}
    relationships = []
    for number, end1, card1, label, card2, end2, _source in table_rows(text, "## Relationships"):
        names = [end1] + [part.strip() for part in end2.split("+")]
        cards = [card1] + [part.strip() for part in card2.split("+")]
        if len(names) != len(cards) or any(n not in entities for n in names) or any(c not in CARDINALITIES for c in cards):
            sys.exit(f"Relationships: bad row {number}")
        composite = label if label in entities else None
        if composite and entities[composite]["kind"] != "Composite":
            sys.exit(f"Relationships: row {number} is named after {composite}, which is not a composite entity")
        if not composite and len(names) != 2:
            sys.exit(f"Relationships: row {number} has {len(names)} ends but is not named after a composite entity")
        relationships.append({"number": int(number), "ends": list(zip(names, cards)), "label": label,
                              "composite": composite})
    for name, entity in entities.items():
        if entity["kind"] == "Composite":
            rows = [r for r in relationships if r["composite"] == name]
            if len(rows) != 1 or sorted(n for n, _ in rows[0]["ends"]) != sorted(entity["by"]):
                sys.exit(f"{name}: needs one relationship named after it, between {' + '.join(entity['by'])}")
        elif entity["kind"] == "Weak":
            rows = [r for r in relationships if sorted(n for n, _ in r["ends"]) == sorted([name] + entity["by"])]
            if len(entity["by"]) != 1 or len(rows) != 1 or dict(rows[0]["ends"])[entity["by"][0]] != "1":
                sys.exit(f"{name}: needs one supporting relationship with exactly one {entity['by']}")
    used = {name for r in relationships for name in [n for n, _ in r["ends"]] + [r["composite"]] if name}
    if used != set(entities):
        sys.exit(f"Entities without relationships: {sorted(set(entities) - used)}")
    return entities, relationships


def composite_card(relationship, position):
    """How many of a composite entity one entity at an end has: as many as it has of the other ends together."""
    others = [CARDINALITIES[card] for k, (_, card) in enumerate(relationship["ends"]) if k != position]
    minimum = min(low for low, _ in others)
    many = any(high for _, high in others)
    return next(card for card, value in CARDINALITIES.items() if value == (minimum, many))


def lines_of(relationship, names):
    """The lines a relationship draws between the given nodes, each with the number of entities at both ends.

    A composite entity has one line to each entity it links, exactly one of which every composite has; these lines
    carry no verb, because the composite's name says what it links.
    """
    cards = [card for _, card in relationship["ends"]]
    if relationship["composite"]:
        return [{"a": name, "card_a": "1", "b": relationship["composite"], "card_b": composite_card(relationship, i),
                 "label": "", "number": relationship["number"]} for i, name in enumerate(names)]
    return [{"a": names[0], "card_a": cards[0], "b": names[1], "card_b": cards[1], "label": relationship["label"],
             "number": relationship["number"]}]


def nodes_of(relationship):
    """The entities a relationship draws: its ends, and the composite entity that stands for it."""
    names = [name for name, _ in relationship["ends"]]
    return names + [relationship["composite"]] if relationship["composite"] else names


def overview_diagram(entities, relationships):
    """Every entity and line; a hub end whose other end is in another area becomes a dashed copy of the hub."""
    nodes = {name: {"vi": entity["vi"], "dashed": False} for name, entity in entities.items()}
    lines = []
    for relationship in relationships:
        names = [name for name, _ in relationship["ends"]]
        if not relationship["composite"] and names[0] != names[1]:
            for side, (hub, other) in enumerate(((names[0], names[1]), (names[1], names[0]))):
                if hub in HUBS and entities[hub]["area"] != entities[other]["area"]:
                    copy = f"{hub}#{relationship['number']}"
                    nodes[copy] = {"vi": entities[hub]["vi"], "dashed": True}
                    names[side] = copy
        lines += lines_of(relationship, names)
    return nodes, lines


def area_diagram(area, entities, relationships):
    """The relationships of one area, with the entities of other areas dashed."""
    chosen = [r for r in relationships if any(entities[name]["area"] == area for name in nodes_of(r))]
    names = sorted({name for r in chosen for name in nodes_of(r)}, key=list(entities).index)
    nodes = {name: {"vi": entities[name]["vi"], "dashed": entities[name]["area"] != area} for name in names}
    return nodes, [line for r in chosen for line in lines_of(r, [name for name, _ in r["ends"]])]


def diagrams(entities, relationships):
    """Every page by its key: title, nodes and lines."""
    pages = {OVERVIEW: ("Overview", *overview_diagram(entities, relationships))}
    for title, slug in AREAS:
        pages[slug] = (title, *area_diagram(title, entities, relationships))
    return pages


def grid_size(key, count):
    """Columns and rows of the grid a page is laid out on, with free cells to move entities through."""
    if key == OVERVIEW:
        return OVERVIEW_GRID
    columns = max(4, math.ceil(math.sqrt(count * 2)))
    return columns, max(3, math.ceil(columns * 0.7))


def box_half_i(name, node):
    """Half width of a node box in pitches, from its two lines of text."""
    label = name.split("#")[0]
    return math.ceil((max(len(label) * 7.6, len(node["vi"]) * 5.4) / 2 + 19) / PITCH)


def segments_cross(p1, p2, q1, q2, np):
    """Matrix: segment p1p2[i] properly crosses q1q2[j]."""
    def orient(a, b, c):
        return np.sign((b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0]))
    a, b, c, d = p1[:, None], p2[:, None], q1[None], q2[None]
    return (orient(a, b, c) * orient(a, b, d) < 0) & (orient(c, d, a) * orient(c, d, b) < 0)


def segments_hit_boxes(p1, p2, centers, halves, np):
    """Matrix: segment i passes through box j (slab method)."""
    direction = (p2 - p1)[:, None]
    low = centers[None] - halves[None] + 1 - p1[:, None]
    high = centers[None] + halves[None] - 1 - p1[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        t1, t2 = low / direction, high / direction
    inside = (low <= 0) & (high >= 0)
    t_min = np.where(direction == 0, np.where(inside, -np.inf, np.inf), np.minimum(t1, t2))
    t_max = np.where(direction == 0, np.where(inside, np.inf, -np.inf), np.maximum(t1, t2))
    return np.maximum(t_min.max(axis=2), 0) < np.minimum(t_max.min(axis=2), 1)


class Grid:
    """Cost of placing the nodes of a page on grid cells, with each line taken as straight from centre to centre:
    crossings, lines through boxes, lines between two rows and two columns, length."""

    def __init__(self, nodes, lines, columns, np):
        self.np = np
        self.columns = columns
        self.names = list(nodes)
        index = {name: i for i, name in enumerate(self.names)}
        pairs = sorted({tuple(sorted((index[line["a"]], index[line["b"]]))) for line in lines if line["a"] != line["b"]})
        self.a = np.array([pair[0] for pair in pairs])
        self.b = np.array([pair[1] for pair in pairs])
        self.share = ((self.a[:, None] == self.a[None]) | (self.a[:, None] == self.b[None])
                      | (self.b[:, None] == self.a[None]) | (self.b[:, None] == self.b[None]))
        self.halves = np.array([(box_half_i(n, nodes[n]) * PITCH, BOX_HALF_J * PITCH) for n in self.names], float)
        self.not_end = np.ones((len(pairs), len(self.names)), bool)
        self.not_end[np.arange(len(pairs)), self.a] = False
        self.not_end[np.arange(len(pairs)), self.b] = False

    def cost(self, cells):
        """Weighted cost of a placement."""
        np = self.np
        xy = np.stack([(cells % self.columns) * CELL_W, (cells // self.columns) * CELL_H], axis=1).astype(float)
        p1, p2 = xy[self.a], xy[self.b]
        crossings = int(np.triu(segments_cross(p1, p2, p1, p2, np) & ~self.share, 1).sum())
        through = int((segments_hit_boxes(p1, p2, xy, self.halves, np) & self.not_end).sum())
        delta = (p2 - p1) / [CELL_W, CELL_H]
        oblique = int(((delta[:, 0] != 0) & (delta[:, 1] != 0)).sum())
        return (crossings * COST_CROSSING + through * COST_THROUGH + oblique * COST_OBLIQUE
                + float(np.abs(delta).sum()))


class Router:
    """Routes the lines of a page along horizontal and vertical tracks, each with at most two bends.

    A lattice point is (i, j), its column and row of tracks. Every line leaves its entity at a point of the border,
    straight out of that side. The router tries every straight, L-shaped and Z-shaped route between the two boxes and
    keeps the cheapest: no track point inside a box or shared with a parallel line, then the fewest points shared with
    a line across, then the fewest bends and the shortest length.
    """

    def __init__(self, nodes, positions, np, rules=Rules()):
        self.np = np
        self.rules = rules
        halves = {name: box_half_i(name, node) for name, node in nodes.items()}
        origin_i, origin_j = RIM + max(halves.values()), RIM + BOX_HALF_J
        columns = max(column for column, _ in positions.values())
        rows = max(row for _, row in positions.values())
        shape = (2 * origin_j + rows * CELL_J + 1, 2 * origin_i + columns * CELL_I + 1)
        self.boxes = {}
        self.blocked = np.zeros(shape, int)
        for name, (column, row) in positions.items():
            centre_i, centre_j = origin_i + column * CELL_I, origin_j + row * CELL_J
            box = (centre_i - halves[name], centre_i + halves[name], centre_j - BOX_HALF_J, centre_j + BOX_HALF_J)
            self.boxes[name] = box
            self.blocked[box[2]:box[3] + 1, box[0]:box[1] + 1] = 1
        self.positions = positions
        self.horizontal = np.zeros(shape, int)
        self.vertical = np.zeros(shape, int)
        self.ends = np.zeros(shape, int)
        # Points beside a horizontal line in the rows above and below it, and beside a vertical line in the columns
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

    def refresh(self, rows, columns):
        """Running totals along some rows and some columns, so any stretch of a track is summed at once."""
        for total, grid in zip(self.sums_h, self.grids_h):
            total[rows, 1:] = grid[rows].cumsum(axis=1)
        for total, grid in zip(self.sums_v, self.grids_v):
            total[1:, columns] = grid[:, columns].cumsum(axis=0)

    def run_h(self, j, start, end):
        """Blocked, shared, crossed, beside and end points of the horizontal stretch of row j between two columns."""
        low, high = self.np.minimum(start, end), self.np.maximum(start, end)
        return self.sums_h[:, j, high + 1] - self.sums_h[:, j, low]

    def run_v(self, i, start, end):
        """Blocked, shared, crossed, beside and end points of the vertical stretch of column i between two rows."""
        low, high = self.np.minimum(start, end), self.np.maximum(start, end)
        return self.sums_v[:, high + 1, i] - self.sums_v[:, low, i]

    def price(self, runs, bends, length, off_centre, own_end):
        """Cost of a route from the totals of its stretches; its two ends are the only points allowed on a box.
        own_end counts the points of other lines within its own two ends."""
        rules = self.rules
        return ((runs[0] - 2) * rules.blocked + runs[1] * rules.overlap + runs[2] * rules.cross
                + runs[3] * rules.beside + (runs[4] + own_end) * rules.at_end + bends * rules.bend
                + length * rules.length + off_centre * rules.port)

    def ports(self, box):
        """Border points a line can leave a box from: (i, j, direction, distance from the middle of the side, points of
        other lines within END tracks straight out), for the left and right sides and for the top and bottom, where
        every second point is used."""
        i0, i1, j0, j1 = box
        centre_i, centre_j = (i0 + i1) // 2, (j0 + j1) // 2
        h, v = self.horizontal, self.vertical
        sides = [(i, j, way, abs(j - centre_j), int(sum(h[j, i + way * k] + v[j, i + way * k] for k in range(1, END + 1))))
                 for i, way in ((i0, -1), (i1, 1)) for j in range(j0 + 1, j1)]
        ends = [(i, j, way, abs(i - centre_i), int(sum(h[j + way * k, i] + v[j + way * k, i] for k in range(1, END + 1))))
                for j, way in ((j0, -1), (j1, 1)) for i in range(i0 + 1, i1) if (i - centre_i) % 2 == 0]
        return sides, ends

    def facing(self, ports_a, ports_b, sides):
        """Costs of the straight and Z-shaped routes between the ports of two boxes that face the same way, out of the
        sides or out of the tops and bottoms, with a function giving the path of a candidate. Candidates run pair by
        pair of ports, then by the track the route crosses on."""
        np = self.np
        out, across, middles = (self.run_h, self.run_v, self.all_i) if sides else (self.run_v, self.run_h, self.all_j)
        # Along: the coordinate a route leaves its box along; aside: the other one
        along_a, aside_a, way_a, off_a, own_a = (np.array([[p[0 if sides else 1], p[1 if sides else 0], *p[2:]]
                                                           for p in ports_a]).T[..., None, None])
        along_b, aside_b, way_b, off_b, own_b = (np.array([[p[0 if sides else 1], p[1 if sides else 0], *p[2:]]
                                                           for p in ports_b]).T[:, None, :, None])
        middle = middles[None, None, :]
        offs, owns = off_a + off_b, own_a + own_b
        level = aside_a == aside_b
        straight = level & (way_a == -way_b) & ((along_b - along_a) * way_a >= 2)
        straight_costs = self.price(out(aside_a, along_a, along_b), 0, abs(along_b - along_a), offs, owns)
        valid = ~level & ((middle - along_a) * way_a >= 2) & ((middle - along_b) * way_b >= 2)
        runs = out(aside_a, along_a, middle) + across(middle, aside_a, aside_b) + out(aside_b, middle, along_b)
        z_costs = self.price(runs, 2, abs(middle - along_a) + abs(aside_b - aside_a) + abs(middle - along_b), offs, owns)
        costs = np.where(level, np.where(straight & (middle == middles[0]), straight_costs, np.inf),
                         np.where(valid, z_costs, np.inf))

        def path_of(k):
            pair, m = divmod(k, len(middles))
            first, second = ports_a[pair // len(ports_b)], ports_b[pair % len(ports_b)]
            if first[1 if sides else 0] == second[1 if sides else 0]:
                return [first[:2], second[:2]]
            m = int(middles[m])
            if sides:
                return [first[:2], (m, first[1]), (m, second[1]), second[:2]]
            return [first[:2], (first[0], m), (second[0], m), second[:2]]
        return costs.ravel(), path_of

    def turning(self, sides, ends, reverse):
        """Costs of the L-shaped routes out of a side of one box into the top or bottom of the other, with a function
        giving the path of a candidate; candidates run by side of the second box, then by port, then by turning
        column."""
        np = self.np
        blocks = []
        for way_end in (-1, 1):
            group = [port for port in ends if port[2] == way_end]
            if not group:
                continue
            turn = np.array([port[0] for port in group])[None, :]
            off_end = np.array([port[3] for port in group])[None, :]
            own_end = np.array([port[4] for port in group])[None, :]
            j_end = group[0][1]
            i_side, j_side, way_side, off_side, own_side = np.array(sides).T[..., None]
            runs = self.run_h(j_side, i_side, turn) + self.run_v(turn, j_side, j_end + 0 * turn)
            length = abs(turn - i_side) + abs(j_end - j_side)
            valid = ((turn - i_side) * way_side >= 2) & ((j_side - j_end) * way_end >= 2)
            costs = np.where(valid, self.price(runs, 1, length, off_side + off_end, own_side + own_end), np.inf)

            def path_of(k, turn=turn[0], j_end=j_end):
                side = sides[k // len(turn)]
                path = [side[:2], (int(turn[k % len(turn)]), side[1]), (int(turn[k % len(turn)]), j_end)]
                return path[::-1] if reverse else path
            blocks.append((costs.ravel(), path_of))
        return blocks

    def route(self, a, b):
        """Cheapest route between two boxes as lattice points: of all its straight, L-shaped and Z-shaped routes, the
        first of the cheapest in the order of facing sides, facing tops and bottoms, then sides into tops and
        bottoms."""
        np = self.np
        sides_a, ends_a = self.ports(self.boxes[a])
        sides_b, ends_b = self.ports(self.boxes[b])
        blocks = [self.facing(sides_a, sides_b, True), self.facing(ends_a, ends_b, False),
                  *self.turning(sides_a, ends_b, False), *self.turning(sides_b, ends_a, True)]
        costs = np.concatenate([block for block, _ in blocks])
        k = int(np.argmin(costs))
        if costs[k] == np.inf:
            return None
        for block, path_of in blocks:
            if k < len(block):
                return [(int(i), int(j)) for i, j in path_of(k)]
            k -= len(block)

    def loop(self, name, lines):
        """Line of a self relationship: out of the top or bottom and back into a side, around the corner of the box
        that faces the fewest entities it is related to."""
        i0, i1, j0, j1 = self.boxes[name]
        column, row = self.positions[name]
        others = [self.positions[line["b"] if line["a"] == name else line["a"]] for line in lines
                  if name in (line["a"], line["b"]) and line["a"] != line["b"]]

        def facing(corner):
            return sum(((c - column) * corner[0] >= 0) + ((r - row) * corner[1] >= 0) for c, r in others)
        sx, sy = min(((1, -1), (-1, -1), (1, 1), (-1, 1)), key=facing)
        i_edge, j_edge = (i1 if sx > 0 else i0), (j1 if sy > 0 else j0)
        return [(i_edge - sx, j_edge), (i_edge - sx, j_edge + 2 * sy), (i_edge + 2 * sx, j_edge + 2 * sy),
                (i_edge + 2 * sx, j_edge - sy), (i_edge, j_edge - sy)]

    def mark(self, path, sign):
        """Add a path to the tracks, or take it off, with the END tracks out of each of its boxes, and update the running
        totals of the rows and columns it touched."""
        last_j, last_i = self.horizontal.shape[0] - 1, self.horizontal.shape[1] - 1
        changed = []
        for (i1, j1), (i2, j2) in pairwise(path):
            if j1 == j2:
                low, high = min(i1, i2), max(i1, i2) + 1
                self.horizontal[j1, low:high] += sign
                for j in (j1 - 1, j1 + 1):
                    if 0 <= j <= last_j:
                        self.beside_h[j, low:high] += sign
                changed.append((slice(max(0, j1 - 1), j1 + 2), slice(low, high)))
            else:
                low, high = min(j1, j2), max(j1, j2) + 1
                self.vertical[low:high, i1] += sign
                for i in (i1 - 1, i1 + 1):
                    if 0 <= i <= last_i:
                        self.beside_v[low:high, i] += sign
                changed.append((slice(low, high), slice(max(0, i1 - 1), i1 + 2)))
        for i, j in end_points(path):
            self.ends[j, i] += sign
            changed.append((slice(j, j + 1), slice(i, i + 1)))
        for rows, columns in changed:
            self.refresh(rows, columns)

    def route_all(self, lines, passes=ROUTE_PASSES):
        """Route every line, shortest first, then route each again around the others."""
        for index, line in enumerate(lines):
            if line["a"] == line["b"]:
                self.paths[index] = self.loop(line["a"], lines)
                self.mark(self.paths[index], 1)

        def span(index):
            (ca, ra), (cb, rb) = self.positions[lines[index]["a"]], self.positions[lines[index]["b"]]
            return abs(ca - cb) + abs(ra - rb)
        order = sorted((index for index, line in enumerate(lines) if line["a"] != line["b"]), key=span)
        for _ in range(passes):
            for index in order:
                if index in self.paths:
                    self.mark(self.paths[index], -1)
                self.paths[index] = self.route(lines[index]["a"], lines[index]["b"])
                self.mark(self.paths[index], 1)
        return [self.paths[index] for index in range(len(lines))]

    def quality(self, paths):
        """Pairs of lines that share a track point, lines with a point on a box besides their two ends, the most bends
        of a line between two entities, pairs where one line has a point within the END tracks of the other, and pairs
        that run side by side one track apart for at least a pitch."""
        covered = []
        stretches = []
        for index, path in enumerate(paths):
            points = set()
            for (i1, j1), (i2, j2) in pairwise(path):
                points |= {(i, j) for i in range(min(i1, i2), max(i1, i2) + 1) for j in range(min(j1, j2), max(j1, j2) + 1)}
                stretches.append((index, j1, min(i1, i2), max(i1, i2)) if j1 == j2
                                 else (index, -1 - i1, min(j1, j2), max(j1, j2)))
            covered.append(points)
        crossings = sum(1 for first, second in combinations(covered, 2) if first & second)
        through = sum(1 for points in covered if sum(int(self.blocked[j, i]) for i, j in points) > 2)
        bends = max((len(path) - 2 for path in paths if len(path) != 5), default=0)
        zones = [set(end_points(path)) for path in paths]
        ends = sum(1 for a, b in combinations(range(len(paths)), 2) if covered[a] & zones[b] or covered[b] & zones[a])
        # A track is a row (0 and up) or a column (-1 and down); one apart in the same direction is beside
        close = {tuple(sorted((s[0], t[0]))) for s, t in combinations(stretches, 2)
                 if s[0] != t[0] and (s[1] >= 0) == (t[1] >= 0) and abs(s[1] - t[1]) == 1
                 and min(s[3], t[3]) - max(s[2], t[2]) >= 1}
        return Quality(crossings, through, bends, ends, len(close))


def end_points(path):
    """The END track points straight out of the box at each end of a path."""
    points = []
    for start, toward in ((path[0], path[1]), (path[-1], path[-2])):
        di, dj = (toward[0] > start[0]) - (toward[0] < start[0]), (toward[1] > start[1]) - (toward[1] < start[1])
        reach = min(END, abs(toward[0] - start[0]) + abs(toward[1] - start[1]))
        points += [(start[0] + di * k, start[1] + dj * k) for k in range(1, reach + 1)]
    return points


def anneal(key, seed, steps, seconds):
    """One simulated-annealing run of a page from a Kamada-Kawai start snapped to the grid, refined for a number of seconds on the routed lines; returns
    the page's key, the routed crossings and lines through boxes, the cost and the positions."""
    import networkx as nx
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    _title, nodes, lines = diagrams(*read_model())[key]
    columns, rows = grid_size(key, len(nodes))
    grid = Grid(nodes, lines, columns, np)
    count = len(grid.names)
    graph = nx.Graph()
    graph.add_nodes_from(range(count))
    graph.add_edges_from(zip(grid.a, grid.b))
    start = nx.kamada_kawai_layout(graph, pos=nx.spring_layout(graph, seed=seed))
    points = np.array([start[i] for i in range(count)])
    spread = points.max(0) - points.min(0)
    points = (points - points.min(0)) / np.where(spread == 0, 1, spread) * [columns - 1, rows - 1]
    cells_xy = np.array([(c % columns, c // columns) for c in range(columns * rows)], float)
    assigned_nodes, assigned_cells = linear_sum_assignment(np.hypot(*(points[:, None] - cells_xy[None]).transpose(2, 0, 1)))
    cells = np.empty(count, int)
    cells[assigned_nodes] = assigned_cells
    rng = random.Random(seed)
    current = best = grid.cost(cells)
    best_cells = cells.copy()
    temperature = 60.0
    cooling = 0.0008 ** (1 / steps)
    for _ in range(steps):
        i = rng.randrange(count)
        target = rng.randrange(columns * rows)
        old = cells[i]
        occupant = np.where(cells == target)[0]
        cells[i] = target
        if len(occupant):
            cells[occupant[0]] = old
        new = grid.cost(cells)
        if new <= current or rng.random() < math.exp((current - new) / temperature):
            current = new
            if new < best:
                best, best_cells = new, cells.copy()
        else:
            cells[i] = old
            if len(occupant):
                cells[occupant[0]] = target
        temperature = max(0.05, temperature * cooling)
    used_columns, used_rows = best_cells % columns, best_cells // columns
    # Drop empty rows and columns so the page is no larger than it needs to be
    column_rank = {c: k for k, c in enumerate(sorted(set(used_columns)))}
    row_rank = {r: k for k, r in enumerate(sorted(set(used_rows)))}
    positions = {name: [column_rank[c], row_rank[r]] for name, c, r in zip(grid.names, used_columns, used_rows)}
    rules = RULES.get(key, Rules())
    positions = refine(nodes, lines, positions, rng, seconds, np, rules)
    return key, routed_cost(nodes, lines, positions, np, rules), positions


def routed_cost(nodes, lines, positions, np, rules, passes=ROUTE_PASSES):
    """Cost of a placement once its lines are routed, by the weights of its page's rules."""
    router = Router(nodes, positions, np, rules)
    paths = router.route_all(lines, passes)
    quality = router.quality(paths)
    length = sum(abs(i1 - i2) + abs(j1 - j2) for path in paths for (i1, j1), (i2, j2) in pairwise(path))
    return (quality.through * rules.through + quality.ends * rules.ends + quality.close * rules.close
            + quality.crossings * rules.crossing + length * rules.pitch)


def refine(nodes, lines, positions, rng, seconds, np, rules, heat=0.0, limits=None):
    """Improve a placement on its routed lines for a number of seconds: move an entity to a nearby or any cell, swapping
    it with the entity there, or swap two whole rows or columns. A worse move is kept with a chance that falls as the
    heat cools to nothing; without heat only moves that cross no more are kept. Returns the best placement met. The
    grid may grow by one row and one column, or up to the given limits."""
    positions = {name: tuple(cell) for name, cell in positions.items()}
    names = list(positions)
    columns, rows = limits or (max(column for column, _ in positions.values()) + 2,
                               max(row for _, row in positions.values()) + 2)
    current = best = routed_cost(nodes, lines, positions, np, rules)
    best_positions = dict(positions)
    began = time.monotonic()
    while (spent := time.monotonic() - began) < seconds:
        temperature = heat * (1 - spent / seconds)
        before = dict(positions)
        draw = rng.random()
        if draw < 0.1:
            axis = rng.randrange(2)
            first, second = rng.sample(range(columns if axis == 0 else rows), 2)
            for name, cell in before.items():
                if cell[axis] in (first, second):
                    moved = list(cell)
                    moved[axis] = second if cell[axis] == first else first
                    positions[name] = tuple(moved)
        else:
            name = rng.choice(names)
            column, row = positions[name]
            if draw < 0.8:
                target = (column + rng.randint(-2, 2), row + rng.randint(-2, 2))
            else:
                target = (rng.randrange(columns), rng.randrange(rows))
            if target == (column, row) or not (0 <= target[0] < columns and 0 <= target[1] < rows):
                continue
            other = next((n for n, cell in positions.items() if cell == target), None)
            positions[name] = target
            if other:
                positions[other] = (column, row)
        new = routed_cost(nodes, lines, positions, np, rules)
        if new <= current or (temperature > 0 and rng.random() < math.exp((current - new) / temperature)):
            current = new
            if new < best:
                best, best_positions = new, dict(positions)
        else:
            positions = before
    return {name: list(cell) for name, cell in best_positions.items()}


def improve_run(key, seed, seconds, positions, heat, limits):
    """One refining run of a page from a saved placement; returns its cost as the drawing routes it and the
    placement."""
    import numpy as np

    _title, nodes, lines = diagrams(*read_model())[key]
    rules = RULES.get(key, Rules())
    positions = refine(nodes, lines, positions, random.Random(seed), seconds, np, rules, heat, limits)
    return routed_cost(nodes, lines, positions, np, rules), positions


def measure(key, nodes, lines, positions, np):
    """Quality of a page as the drawing routes it."""
    router = Router(nodes, positions, np, RULES.get(key, Rules()))
    return router.quality(router.route_all(lines))


def improve(pages, workers, minutes, patience, drawio):
    """Refine the saved placements of the pages with crossings, many runs at a time from the best placement found so
    far, until a page reaches its fewest possible crossings or has not improved for a number of rounds in a row. A page
    whose relationships cannot be drawn on a plane without a crossing needs at least one. Pages share the runs by their
    number of lines. Every improvement is saved to layout.json and conceptual.drawio at once."""
    import networkx as nx
    import numpy as np

    layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    scores, measured, floor = {}, {}, {}
    for key, (_title, nodes, lines) in pages.items():
        scores[key] = routed_cost(nodes, lines, layout[key], np, RULES.get(key, Rules()))
        measured[key] = measure(key, nodes, lines, layout[key], np)
        graph = nx.Graph((line["a"], line["b"]) for line in lines if line["a"] != line["b"])
        floor[key] = 0 if nx.check_planarity(graph)[0] else 1
    stale = {key: 0 for key in pages}

    def finished(key):
        quality = measured[key]
        return (stale[key] >= patience or not (quality.through or quality.ends or quality.close)
                and quality.crossings <= floor[key])
    seed = 1000
    with ProcessPoolExecutor(max_workers=workers) as pool:
        while True:
            active = [key for key in pages if not finished(key)]
            if not active:
                break
            shares = [key for key in active for _ in range(max(1, round(len(pages[key][2]) / 30)))]
            runs = []
            for index in range(workers):
                key = shares[index % len(shares)]
                columns, rows = grid_size(key, len(pages[key][1]))
                limits = (max(columns, max(c for c, _ in layout[key].values()) + 1) + 1,
                          max(rows, max(r for _, r in layout[key].values()) + 1) + 2)
                seed += 1
                # Half the runs only climb; the others start hot enough to leave a local best
                runs.append((key, seed, minutes * 60, layout[key], 0.0 if index % 2 else 3.0, limits))
            results = list(pool.map(improve_run, *zip(*runs)))
            better = set()
            for (key, *_rest), (score, positions) in zip(runs, results):
                if score < scores[key] - 1e-9:
                    scores[key], layout[key] = score, positions
                    better.add(key)
            for key in better:
                measured[key] = measure(key, *pages[key][1:], layout[key], np)
            for key in active:
                stale[key] = 0 if key in better else stale[key] + 1
            if better:
                LAYOUT.write_text(json.dumps(layout, indent=1) + "\n", encoding="utf-8")
                write_drawio(pages, layout, np, quiet=True)
            print(time.strftime("%H:%M"), ", ".join(
                f"{key} {measured[key].crossings} crossings {measured[key].ends} at ends {measured[key].close} close "
                f"cost {scores[key]:.2f}" + (" done" if finished(key) else "") for key in active), flush=True)


def segment_hits_box(a, b, box, margin=0.0):
    """Whether a segment passes through a box grown by a margin (slab method)."""
    x, y, width, height = box
    low, high = 0.0, 1.0
    for start, delta, near, far in ((a[0], b[0] - a[0], x - margin, x + width + margin),
                                    (a[1], b[1] - a[1], y - margin, y + height + margin)):
        if delta == 0:
            if not near < start < far:
                return False
            continue
        t1, t2 = (near - start) / delta, (far - start) / delta
        low, high = max(low, min(t1, t2)), min(high, max(t1, t2))
    return low < high


def place_labels(lines, paths, boxes):
    """Place each verb on its line: (fraction along the line, shift across it, faults, lines of text), for the lines
    that have one.

    A verb sits on a stretch of its line, a horizontal one where it fits, clear of boxes, other verbs, other lines and
    the crow's foot symbols at both ends. On a horizontal stretch it is one line of text, which fits between two
    tracks. The verb of a self relationship sits outside its loop. Faults counts what the chosen place still overlaps.
    """
    placed, result = [], {}
    lengths = [sum(math.dist(a, b) for a, b in pairwise(path)) for path in paths]
    for i in sorted((i for i, line in enumerate(lines) if line["label"]), key=lambda i: lengths[i]):
        path, label = paths[i], lines[i]["label"]
        candidates = []
        if lines[i]["a"] == lines[i]["b"]:
            text = textwrap.wrap(label, 14)
            lift = math.copysign(len(text) * 6.5 + 4, path[1][1] - path[0][1])
            fraction = (math.dist(path[0], path[1]) + math.dist(path[1], path[2]) / 2) / lengths[i]
            candidates.append(((path[1][0] + path[2][0]) / 2, path[1][1] + lift, text, fraction, lift, 0))
        else:
            before = 0.0
            for a, b in pairwise(path):
                length = math.dist(a, b)
                flat = a[1] == b[1]
                text = [label] if flat and len(label) * 5.8 + 6 <= length - 2 * MARKER else textwrap.wrap(label, 14)
                for part in (0.5, 0.35, 0.65, 0.2, 0.8):
                    candidates.append((a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part, text,
                                       (before + length * part) / lengths[i], 0.0,
                                       (0 if flat else 3) + abs(part - 0.5)))
                before += length
        best = None
        for cx, cy, text, fraction, lift, preference in candidates:
            half_w, half_h = max(len(part) for part in text) * 2.9 + 3, len(text) * 6.5
            rect = (cx - half_w, cy - half_h, 2 * half_w, 2 * half_h)
            faults = sum(rect[0] < x + w + 2 and x - 2 < rect[0] + rect[2] and rect[1] < y + h + 2 and y - 2 < rect[1] + rect[3]
                         for x, y, w, h in boxes.values())
            faults += sum(rect[0] < x + w and x < rect[0] + rect[2] and rect[1] < y + h and y < rect[1] + rect[3]
                          for x, y, w, h in placed)
            faults += sum(segment_hits_box(a, b, rect) for k, other in enumerate(paths) if k != i
                          for a, b in pairwise(other))
            faults += sum(rect[0] - MARKER < x < rect[0] + rect[2] + MARKER and rect[1] - MARKER < y < rect[1] + rect[3] + MARKER
                          for x, y in (path[0], path[-1])) if not lift else 0
            if best is None or faults * 100 + preference < best[0]:
                best = (faults * 100 + preference, fraction, lift, faults, text, rect)
        placed.append(best[5])
        result[i] = best[1:5]
    return result


def page_xml(key, title, nodes, lines, positions, np):
    """One draw.io page and its measured quality. Lines stay attached to their entities and verbs to their lines."""
    router = Router(nodes, positions, np, RULES.get(key, Rules()))
    routed = router.route_all(lines)
    quality = router.quality(routed)
    boxes = {name: (i0 * PITCH, j0 * PITCH, (i1 - i0) * PITCH, (j1 - j0) * PITCH)
             for name, (i0, i1, j0, j1) in router.boxes.items()}
    paths = [[(i * PITCH, j * PITCH) for i, j in path] for path in routed]
    labels = place_labels(lines, paths, boxes)
    left = min(x for x, _, _, _ in boxes.values())
    top = min(y for _, y, _, _ in boxes.values())
    right = max(x + width for x, _, width, _ in boxes.values())
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>',
             f'<mxCell id="title" value={quoteattr("Conceptual ERD — " + title)} style="text;html=1;fontFamily=Arial;'
             f'fontSize=22;fontStyle=1;align=center;verticalAlign=middle;" vertex="1" parent="1">'
             f'<mxGeometry x="{(left + right) / 2 - 200}" y="{top - (RIM + 4) * PITCH}" width="400" height="30" '
             f'as="geometry"/></mxCell>']
    for name, node in nodes.items():
        x, y, width, height = boxes[name]
        label = (f'<font style="font-size:14px">{name.split("#")[0]}</font><br>'
                 f'<i><font style="font-size:10px">{node["vi"]}</font></i>')
        style = (f"rounded=0;whiteSpace=wrap;html=1;fillColor={FILL};strokeColor={LINE};fontFamily=Arial;spacing=0;"
                 + ("dashed=1;dashPattern=5 2;" if node["dashed"] else ""))
        cells.append(f'<mxCell id={quoteattr(name)} value={quoteattr(label)} style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{width}" height="{height}" as="geometry"/></mxCell>')
    for i, (line, path) in enumerate(zip(lines, paths)):
        identifier = f"line-{line['number']}-{i}"
        # Both ends are pinned where the route meets its boxes
        anchors = ""
        for prefix, (px, py), name in (("exit", path[0], line["a"]), ("entry", path[-1], line["b"])):
            x, y, width, height = boxes[name]
            anchors += (f"{prefix}X={(px - x) / width:.4f};{prefix}Y={(py - y) / height:.4f};"
                        f"{prefix}Dx=0;{prefix}Dy=0;{prefix}Perimeter=0;")
        waypoints = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in path[1:-1])
        cells.append(f'<mxCell id="{identifier}" style="startArrow={MARKERS[line["card_a"]]};'
                     f'endArrow={MARKERS[line["card_b"]]};startFill=0;endFill=0;startSize=10;endSize=10;html=1;'
                     f'rounded=0;strokeColor={LINE};jumpStyle=arc;jumpSize=6;{anchors}" edge="1" '
                     f'parent="1" source={quoteattr(line["a"])} '
                     f'target={quoteattr(line["b"])}><mxGeometry relative="1" as="geometry">'
                     + (f'<Array as="points">{waypoints}</Array>' if waypoints else "") + '</mxGeometry></mxCell>')
        if i in labels:
            fraction, lift, _faults, text = labels[i]
            cells.append(f'<mxCell id="{identifier}-label" value={quoteattr("<br>".join(text))} '
                         f'style="edgeLabel;html=1;align=center;verticalAlign=middle;fontFamily=Arial;fontSize=11;'
                         f'labelBackgroundColor={FILL};" vertex="1" connectable="0" parent="{identifier}">'
                         f'<mxGeometry x="{2 * fraction - 1:.4f}" relative="1" as="geometry">'
                         f'<mxPoint y="{lift:.0f}" as="offset"/></mxGeometry></mxCell>')
    xml = (f'<diagram id="{key}" name="{title}"><mxGraphModel grid="0" page="0"><root>{"".join(cells)}</root>'
           f'</mxGraphModel></diagram>')
    return xml, quality, sum(1 for _, _, faults, _ in labels.values() if faults)


def relayout(pages, seeds, workers, steps, minutes):
    """Anneal the pages from several seeds in parallel, route each result and save the positions of the cheapest, unless
    the saved positions of a page that still matches the tables cost less."""
    import numpy as np

    runs = [(key, seed, steps if key == OVERVIEW else steps // 4, minutes * (60 if key == OVERVIEW else 15))
            for key in pages for seed in range(1, (seeds if key == OVERVIEW else max(4, seeds // 4)) + 1)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(anneal, *zip(*runs)))
    layout = json.loads(LAYOUT.read_text(encoding="utf-8")) if LAYOUT.exists() else {}
    for key, (_title, nodes, lines) in pages.items():
        found = sorted(((cost, positions) for name, cost, positions in results if name == key), key=lambda f: f[0])
        print(f"{key}: cost of each start {[round(cost, 2) for cost, _ in found]}")
        if set(layout.get(key, {})) != set(nodes) or found[0][0] < routed_cost(
                nodes, lines, layout[key], np, RULES.get(key, Rules())):
            layout[key] = found[0][1]
    LAYOUT.write_text(json.dumps(layout, indent=1) + "\n", encoding="utf-8")


def write_drawio(pages, layout, np, quiet=False):
    """Write every page to conceptual.drawio and print what was measured on each."""
    xml = []
    for key, (title, nodes, lines) in pages.items():
        page, quality, overlaps = page_xml(key, title, nodes, lines, layout[key], np)
        xml.append(page)
        if not quiet:
            print(f"{key}: {len(nodes)} boxes, {len(lines)} lines, {quality.crossings} crossings, {quality.ends} at "
                  f"the end of a line, {quality.close} pairs one track apart, {quality.through} lines through boxes, "
                  f"at most {quality.bends} bends, {overlaps} verbs over something")
    DRAWIO.write_text(f'<mxfile>{"".join(xml)}</mxfile>\n', encoding="utf-8", newline="\n")


def export(drawio, arguments, output):
    """Export conceptual.drawio with draw.io desktop."""
    subprocess.run([drawio, "-x", *arguments, "--border", str(MARGIN), "-o", str(output), str(DRAWIO)],
                   check=True, capture_output=True)


def main():
    """Read the tables, optionally search new positions, write conceptual.drawio and export every page."""
    import numpy as np

    parser = argparse.ArgumentParser()
    parser.add_argument("--drawio", default="drawio", help="draw.io desktop executable, which exports the diagrams")
    parser.add_argument("--relayout", nargs="*", metavar="PAGE", help="search new positions of these pages, or all")
    parser.add_argument("--seeds", type=int, default=12)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--steps", type=int, default=150000)
    parser.add_argument("--minutes", type=float, default=12, help="refining time of one start or improving round")
    parser.add_argument("--improve", nargs="+", metavar="PAGE", help="refine the saved positions of these pages")
    parser.add_argument("--patience", type=int, default=4, help="improving rounds without progress before stopping")
    parser.add_argument("--no-export", action="store_true", help="write conceptual.drawio only")
    args = parser.parse_args()
    entities, relationships = read_model()
    pages = diagrams(entities, relationships)
    if args.relayout is not None:
        relayout({key: pages[key] for key in args.relayout or pages}, args.seeds, args.workers, args.steps,
                 args.minutes)
    layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    for key, (_title, nodes, _lines) in pages.items():
        if set(layout.get(key, {})) != set(nodes):
            sys.exit(f"layout.json does not match the tables for {key}; run with --relayout")
    if args.improve:
        improve({key: pages[key] for key in args.improve}, args.workers, args.minutes, args.patience, args.drawio)
        layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    write_drawio(pages, layout, np)
    print(f"{len(entities)} entities, {len(relationships)} relationships")
    if args.no_export:
        return
    for index, key in enumerate(pages, 1):
        exported = HERE / ("conceptual.svg" if key == OVERVIEW else f"conceptual-{key}.svg")
        export(args.drawio, ["-f", "svg", "-p", str(index)], exported)
        # draw.io gives the exported SVG a random id; a fixed one keeps a regenerated file unchanged
        exported.write_text(re.sub(r"ge-svg-[\w-]+", f"ge-svg-{key}", exported.read_text(encoding="utf-8")),
                            encoding="utf-8", newline="\n")
    export(args.drawio, ["-f", "pdf", "--all-pages", "--crop"], HERE / "conceptual-erd.pdf")


if __name__ == "__main__":
    main()
