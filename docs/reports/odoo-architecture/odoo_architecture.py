"""Generate a clean, visual MediLab Odoo Ecosystem diagram as Draw.io XML and SVG.

Minimal text, strong visual hierarchy: minimalist vector icons, short labels,
color-coded module accents, and straight zero-crossing connectors.

Outputs next to this script:
- medilab-odoo-architecture.drawio
- medilab-odoo-architecture.svg

Render medilab-odoo-architecture.png from the SVG with Chromium:
  google-chrome --headless=new --hide-scrollbars --force-device-scale-factor=2 \
    --window-size=1640,800 --screenshot=medilab-odoo-architecture.png \
    medilab-odoo-architecture.svg
"""

from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

CANVAS_W = 1640
CANVAS_H = 800
FONT_FAMILY = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif"

# Clean 24x24 Lucide-style stroke SVG paths
ICONS: dict[str, str] = {
    "palette": (
        '<circle cx="13.5" cy="6.5" r="0.9" fill="currentColor" stroke="none"/>'
        '<circle cx="17.5" cy="10.5" r="0.9" fill="currentColor" stroke="none"/>'
        '<circle cx="8.5" cy="7.5" r="0.9" fill="currentColor" stroke="none"/>'
        '<circle cx="6.5" cy="12.5" r="0.9" fill="currentColor" stroke="none"/>'
        '<path d="M12 2a10 10 0 0 0 0 20c1.4 0 2.2-.9 2.2-2 0-.5-.2-1-.5-1.3-.3-.4-.5-.8-.5-1.3 '
        '0-1.1.9-2 2-2h2.3A4.5 4.5 0 0 0 22 11c0-5-4.5-9-10-9z"/>'
    ),
    "flask": (
        '<path d="M9 3h6"/><path d="M10 3v6.5L4.5 18a2 2 0 0 0 1.7 3h11.6a2 2 0 0 0 1.7-3L14 9.5V3"/>'
        '<path d="M7.2 14.5h9.6"/>'
    ),
    "cart": (
        '<circle cx="9" cy="20" r="1.3"/><circle cx="18" cy="20" r="1.3"/>'
        '<path d="M3 4h2.5l2.2 11h10.8l2-8H6.2"/>'
    ),
    "book": (
        '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v18H6.5A2.5 2.5 0 0 1 4 18.5z"/>'
        '<path d="M4 18.5A2.5 2.5 0 0 1 6.5 16H20"/>'
    ),
    "vial": (
        '<path d="M14.5 3.5l6 6-10 10a3 3 0 0 1-4.2-4.2z"/><path d="M13 5l6 6"/><path d="M9 14h4"/>'
    ),
    "clipboard": (
        '<rect x="5" y="4" width="14" height="17" rx="2"/>'
        '<path d="M9 4V2.8A1 1 0 0 1 10 2h4a1 1 0 0 1 1 1V4"/>'
        '<path d="M9 11h6"/><path d="M9 15h4"/>'
    ),
    "folder": (
        '<path d="M3 7a2 2 0 0 1 2-2h4.5l2 2H19a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
    ),
    "shield": (
        '<path d="M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6z"/><path d="M9.5 12l1.8 1.8 3.5-3.8"/>'
    ),
    "tag": (
        '<path d="M12 3H5a2 2 0 0 0-2 2v7l9 9 9-9-9-9z"/><circle cx="7.5" cy="7.5" r="1.2"/>'
    ),
    "receipt": (
        '<path d="M5 3v18l2.5-1.5L10 21l2-1.5L14 21l2.5-1.5L19 21V3z"/>'
        '<path d="M8.5 8h7"/><path d="M8.5 12h7"/><path d="M8.5 16h4"/>'
    ),
    "chat": (
        '<path d="M21 12a8 8 0 0 1-8 8H5l-2 2V12a9 9 0 1 1 18 0z"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/>'
        '<path d="M12 3a14 14 0 0 1 0 18"/><path d="M12 3a14 14 0 0 0 0 18"/>'
    ),
    "cube": (
        '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5"/>'
        '<path d="M12 12L4 7.5"/><path d="M12 12v9"/>'
    ),
    "mail": (
        '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>'
    ),
    "users": (
        '<circle cx="9" cy="8" r="3"/><path d="M3 19a6 6 0 0 1 12 0"/>'
        '<circle cx="17" cy="9" r="2.2"/><path d="M16.5 14.2A4.5 4.5 0 0 1 21 19"/>'
    ),
    "calendar": (
        '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4"/><path d="M8 3v4"/>'
        '<path d="M3 10h18"/>'
    ),
    "star": (
        '<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.2 6.4 20.2l1.1-6.2L3 9.6l6.2-.9z"/>'
    ),
    "layers": (
        '<path d="M12 3l9 4.5-9 4.5-9-4.5z"/><path d="M3 12l9 4.5 9-4.5"/><path d="M3 16.5L12 21l9-4.5"/>'
    ),
    "lock": (
        '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>'
    ),
    "clock": (
        '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>'
    ),
}


@dataclass
class Box:
    id: str
    x: int
    y: int
    w: int
    h: int
    title: str
    subtitle: str = ""
    icon: str = ""
    icon_color: str = "#334155"
    fill: str = "#FFFFFF"
    stroke: str = "#334155"
    accent: str = ""
    title_color: str = "#0F172A"
    text_color: str = "#64748B"
    stroke_width: float = 1.6
    dashed: bool = False
    radius: int = 12
    badge: str = ""
    badge_fill: str = ""
    title_size: float = 14
    sub_size: float = 11.5
    is_group: bool = False
    title_bottom: bool = False
    shadow: bool = False
    chips: list[str] = field(default_factory=list)


@dataclass
class Arrow:
    id: str
    points: list[tuple[int, int]]
    label: str = ""
    label_pos: tuple[int, int] | None = None
    stroke: str = "#475569"
    stroke_width: float = 2.4
    dashed: bool = False


def build_diagram() -> tuple[list[Box], list[Arrow]]:
    """Build a crisp, icon-driven visual architecture of MediLab inside Odoo 20 Community."""
    boxes: list[Box] = []
    arrows: list[Arrow] = []

    # -------------------------------------------------------------------------
    # OUTER ECOSYSTEM FRAME: Odoo 20 Community (x=32, y=82, w=1576, h=662)
    # -------------------------------------------------------------------------
    boxes.append(
        Box(
            id="odoo_ecosystem",
            x=32,
            y=82,
            w=1576,
            h=662,
            title="Odoo 20 Community Ecosystem",
            badge="Odoo 20 CE",
            badge_fill="#1E293B",
            fill="#F8FAFC",
            stroke="#334155",
            title_color="#0F172A",
            stroke_width=2.0,
            dashed=True,
            radius=16,
            is_group=True,
            title_size=15.5,
        )
    )

    # -------------------------------------------------------------------------
    # LAYER 1: MediLab Custom Submodules (y=128..356)
    #   sol_theme (58..318) | sol_laboratory (358..1052) | sol_commerce (1142..1582)
    # -------------------------------------------------------------------------
    boxes.append(
        Box(
            id="layer_medilab",
            x=52,
            y=128,
            w=1536,
            h=232,
            title="MediLab Submodules",
            badge="Custom Layer",
            badge_fill="#059669",
            fill="#ECFDF5",
            stroke="#10B981",
            title_color="#064E3B",
            stroke_width=1.6,
            radius=13,
            is_group=True,
            title_size=14.5,
        )
    )

    # 1a. sol_theme (Left — optional UI branding)
    boxes.append(
        Box(
            id="mod_theme",
            x=72,
            y=170,
            w=244,
            h=172,
            title="sol_theme",
            subtitle="Optional UI Branding",
            icon="palette",
            icon_color="#0F766E",
            fill="#FFFFFF",
            stroke="#14B8A6",
            accent="#14B8A6",
            title_color="#115E59",
            text_color="#64748B",
            stroke_width=1.6,
            dashed=True,
            radius=11,
            title_size=15.5,
            sub_size=11.5,
            shadow=True,
            chips=["Colors & Icons", "Navigation", "Login & Portal UI"],
        )
    )

    # 1b. sol_laboratory (Center — Core LIMS)
    boxes.append(
        Box(
            id="mod_lab",
            x=354,
            y=170,
            w=694,
            h=172,
            title="sol_laboratory",
            subtitle="Core Laboratory",
            icon="flask",
            icon_color="#047857",
            fill="#FFFFFF",
            stroke="#059669",
            accent="#059669",
            title_color="#065F46",
            text_color="#64748B",
            stroke_width=1.8,
            radius=11,
            is_group=True,
            title_size=15.5,
            shadow=True,
        )
    )

    lab_tiles = [
        ("t_cat", 374, 232, 122, 92, "Catalogs", "book"),
        ("t_sam", 508, 232, 122, 92, "Samples", "vial"),
        ("t_tst", 642, 232, 122, 92, "Testing", "clipboard"),
        ("t_fil", 776, 232, 122, 92, "Lab Files", "folder"),
        ("t_sig", 910, 232, 122, 92, "Signing", "shield"),
    ]
    for cid, x, y, w, h, title, ico in lab_tiles:
        boxes.append(
            Box(
                id=cid,
                x=x,
                y=y,
                w=w,
                h=h,
                title=title,
                icon=ico,
                icon_color="#047857",
                fill="#F0FDF4",
                stroke="#6EE7B7",
                title_color="#065F46",
                stroke_width=1.3,
                radius=9,
                title_size=12.8,
            )
        )

    # 1c. sol_commerce (Right — Commercial & Finance)
    boxes.append(
        Box(
            id="mod_com",
            x=1140,
            y=170,
            w=428,
            h=172,
            title="sol_commerce",
            subtitle="Shop & Finance",
            icon="cart",
            icon_color="#0284C7",
            fill="#FFFFFF",
            stroke="#0284C7",
            accent="#0284C7",
            title_color="#075985",
            text_color="#64748B",
            stroke_width=1.8,
            radius=11,
            is_group=True,
            title_size=15.5,
            shadow=True,
        )
    )

    com_tiles = [
        ("c_ord", 1160, 232, 90, 92, "Orders", "cart"),
        ("c_prc", 1260, 232, 90, 92, "Pricing", "tag"),
        ("c_inv", 1360, 232, 90, 92, "Billing", "receipt"),
        ("c_sup", 1460, 232, 90, 92, "Support", "chat"),
    ]
    for cid, x, y, w, h, title, ico in com_tiles:
        boxes.append(
            Box(
                id=cid,
                x=x,
                y=y,
                w=w,
                h=h,
                title=title,
                icon=ico,
                icon_color="#0369A1",
                fill="#F0F9FF",
                stroke="#7DD3FC",
                title_color="#075985",
                stroke_width=1.3,
                radius=9,
                title_size=12.5,
            )
        )

    # Horizontal dependency arrow: sol_commerce -> sol_laboratory
    arrows.append(
        Arrow(
            id="a_com_lab",
            points=[(1140, 256), (1048, 256)],
            label="depends on",
            label_pos=(1094, 238),
            stroke="#0369A1",
            stroke_width=2.4,
            dashed=True,
        )
    )

    # -------------------------------------------------------------------------
    # LAYER 2: Odoo 20 Community Base Layer (y=424..614)
    #   Title cleanly at bottom so incoming arrows hit inner cards with ZERO overlap.
    # -------------------------------------------------------------------------
    boxes.append(
        Box(
            id="layer_odoo",
            x=52,
            y=424,
            w=1536,
            h=190,
            title="Odoo 20 Community Base Apps",
            badge="Odoo Base Layer",
            badge_fill="#7C3AED",
            fill="#F5F3FF",
            stroke="#8B5CF6",
            title_color="#4C1D95",
            stroke_width=1.6,
            radius=13,
            is_group=True,
            title_bottom=True,
            title_size=14.5,
        )
    )

    # Group 2a: Core, Portal & Mail (x=72..656)
    boxes.append(
        Box(
            id="grp_core",
            x=72,
            y=444,
            w=584,
            h=126,
            title="Core & Collaboration",
            fill="#FFFFFF",
            stroke="#C4B5FD",
            title_color="#5B21B6",
            stroke_width=1.4,
            radius=10,
            is_group=True,
            title_size=12.5,
            shadow=True,
        )
    )
    core_tiles = [
        ("o_base", 90, 476, 174, 80, "Base & Web", "Users · UI · 2FA", "cube"),
        ("o_port", 277, 476, 174, 80, "Portal", "Customer · Lab", "globe"),
        ("o_mail", 464, 476, 174, 80, "Mail & Bus", "Chatter · Alerts", "mail"),
    ]
    for cid, x, y, w, h, title, sub, ico in core_tiles:
        boxes.append(
            Box(
                id=cid,
                x=x,
                y=y,
                w=w,
                h=h,
                title=title,
                subtitle=sub,
                icon=ico,
                icon_color="#6D28D9",
                fill="#FAF5FF",
                stroke="#DDD6FE",
                title_color="#4C1D95",
                text_color="#64748B",
                stroke_width=1.2,
                radius=8,
                title_size=13,
                sub_size=10.8,
            )
        )

    # Group 2b: People & Scheduling (x=680..1048)
    boxes.append(
        Box(
            id="grp_hr",
            x=680,
            y=444,
            w=368,
            h=126,
            title="People & Scheduling",
            fill="#FFFFFF",
            stroke="#C4B5FD",
            title_color="#5B21B6",
            stroke_width=1.4,
            radius=10,
            is_group=True,
            title_size=12.5,
            shadow=True,
        )
    )
    hr_tiles = [
        ("o_hr", 698, 476, 160, 80, "HR & Leave", "Staff · Teams", "users"),
        ("o_cal", 870, 476, 160, 80, "Calendar", "Schedules", "calendar"),
    ]
    for cid, x, y, w, h, title, sub, ico in hr_tiles:
        boxes.append(
            Box(
                id=cid,
                x=x,
                y=y,
                w=w,
                h=h,
                title=title,
                subtitle=sub,
                icon=ico,
                icon_color="#6D28D9",
                fill="#FAF5FF",
                stroke="#DDD6FE",
                title_color="#4C1D95",
                text_color="#64748B",
                stroke_width=1.2,
                radius=8,
                title_size=13,
                sub_size=10.8,
            )
        )

    # Group 2c: Sales & Finance (x=1072..1568)
    boxes.append(
        Box(
            id="grp_sales",
            x=1072,
            y=444,
            w=496,
            h=126,
            title="Sales & Finance",
            fill="#FFFFFF",
            stroke="#C4B5FD",
            title_color="#5B21B6",
            stroke_width=1.4,
            radius=10,
            is_group=True,
            title_size=12.5,
            shadow=True,
        )
    )
    sales_tiles = [
        ("o_sale", 1090, 476, 146, 80, "Sales", "Orders · Packs", "cart"),
        ("o_acc", 1248, 476, 156, 80, "Accounting", "Invoices · VietQR", "receipt"),
        ("o_rat", 1416, 476, 134, 80, "Rating", "Feedback", "star"),
    ]
    for cid, x, y, w, h, title, sub, ico in sales_tiles:
        boxes.append(
            Box(
                id=cid,
                x=x,
                y=y,
                w=w,
                h=h,
                title=title,
                subtitle=sub,
                icon=ico,
                icon_color="#6D28D9",
                fill="#FAF5FF",
                stroke="#DDD6FE",
                title_color="#4C1D95",
                text_color="#64748B",
                stroke_width=1.2,
                radius=8,
                title_size=13,
                sub_size=10.8,
            )
        )

    # -------------------------------------------------------------------------
    # CLEAN STRAIGHT VERTICAL ARROWS (MediLab Submodules -> Odoo Base Layer)
    # -------------------------------------------------------------------------
    links = [
        ("a_theme", 194, "styles", "#0F766E"),
        ("a_lab_core", 505, "uses", "#047857"),
        ("a_lab_hr", 864, "uses", "#047857"),
        ("a_com_sales", 1354, "uses", "#0284C7"),
    ]
    for aid, cx, lbl, col in links:
        arrows.append(
            Arrow(
                id=aid,
                points=[(cx, 342), (cx, 444)],
                label=lbl,
                label_pos=(cx, 392),
                stroke=col,
                stroke_width=2.5,
                dashed=True,
            )
        )

    # -------------------------------------------------------------------------
    # LAYER 3: Odoo Core Engine (y=644..724)
    # -------------------------------------------------------------------------
    boxes.append(
        Box(
            id="layer_core",
            x=52,
            y=644,
            w=1536,
            h=80,
            title="Odoo Core Engine",
            badge="Platform Core",
            badge_fill="#475569",
            fill="#F1F5F9",
            stroke="#64748B",
            title_color="#0F172A",
            stroke_width=1.5,
            radius=11,
            is_group=True,
            title_size=13.5,
        )
    )

    core_pills = [
        ("p_orm", 72, 678, 480, 34, "ORM & Module Registry", "layers"),
        ("p_sec", 580, 678, 480, 34, "Users, Roles & Access Control", "lock"),
        ("p_ops", 1088, 678, 480, 34, "Web UI, PDF Reports & Cron", "clock"),
    ]
    for cid, x, y, w, h, title, ico in core_pills:
        boxes.append(
            Box(
                id=cid,
                x=x,
                y=y,
                w=w,
                h=h,
                title=title,
                icon=ico,
                icon_color="#475569",
                fill="#FFFFFF",
                stroke="#94A3B8",
                title_color="#1E293B",
                stroke_width=1.2,
                radius=7,
                title_size=12.5,
            )
        )

    for idx, cx in enumerate([312, 820, 1328]):
        arrows.append(
            Arrow(
                id=f"a_core_{idx}",
                points=[(cx, 614), (cx, 644)],
                stroke="#64748B",
                stroke_width=2.0,
            )
        )

    return boxes, arrows


# -----------------------------------------------------------------------------
# DRAW.IO XML WRITER
# -----------------------------------------------------------------------------
def drawio_box_value(b: Box) -> str:
    """Format clean label for Draw.io cells."""
    if b.is_group:
        badge_html = ""
        if b.badge:
            badge_html = (
                f'<span style="background:{b.badge_fill};color:#ffffff;padding:2px 8px;'
                f'border-radius:4px;font-size:10.5px;font-weight:700;margin-right:8px;">'
                f"{escape(b.badge)}</span>"
            )
        sub_html = (
            f' <span style="font-size:11.5px;font-weight:400;color:#64748B;">· {escape(b.subtitle)}</span>'
            if b.subtitle
            else ""
        )
        return (
            f'<div style="text-align:left;padding:2px 6px;">{badge_html}'
            f'<span style="font-size:{b.title_size}px;font-weight:700;color:{b.title_color};">'
            f"{escape(b.title)}</span>{sub_html}</div>"
        )

    parts = [
        f'<div style="font-size:{b.title_size}px;font-weight:700;color:{b.title_color};">{escape(b.title)}</div>'
    ]
    if b.subtitle:
        parts.append(
            f'<div style="font-size:{b.sub_size}px;color:{b.text_color};margin-top:2px;">{escape(b.subtitle)}</div>'
        )
    if b.chips:
        chip_html = " ".join(
            f'<span style="display:inline-block;background:#F0FDFA;border:1px solid #99F6E4;'
            f'color:#115E59;padding:2px 7px;border-radius:999px;font-size:10.5px;margin:2px;">'
            f"{escape(c)}</span>"
            for c in b.chips
        )
        parts.append(f'<div style="margin-top:8px;">{chip_html}</div>')
    return f'<div style="text-align:center;padding:4px 6px;">{"".join(parts)}</div>'


def write_drawio(path: Path, boxes: list[Box], arrows: list[Arrow]) -> None:
    """Write an editable Draw.io XML diagram."""
    cells: list[str] = []

    title_val = (
        '<div style="text-align:center;">'
        '<div style="font-size:26px;font-weight:800;color:#0F172A;">'
        "MediLab in the Odoo 20 Community Ecosystem</div>"
        '<div style="font-size:13.5px;color:#64748B;margin-top:2px;">'
        "Custom MediLab submodules and the standard Odoo modules they build on</div></div>"
    )
    cells.append(
        f'        <mxCell id="title" value="{escape(title_val)}" '
        'style="text;html=1;align=center;verticalAlign=middle;strokeColor=none;fillColor=none;" '
        'vertex="1" parent="1">\n'
        f'          <mxGeometry x="60" y="10" width="{CANVAS_W - 120}" height="62" as="geometry" />\n'
        "        </mxCell>"
    )

    for b in boxes:
        val = drawio_box_value(b)
        valign = ("bottom" if b.title_bottom else "top") if b.is_group else "middle"
        align = "left" if b.is_group else "center"
        dashed = "1" if b.dashed else "0"
        style = (
            f"rounded=1;arcSize=12;whiteSpace=wrap;html=1;align={align};"
            f"verticalAlign={valign};fillColor={b.fill};strokeColor={b.stroke};"
            f"strokeWidth={b.stroke_width};dashed={dashed};spacingTop=4;spacingBottom=6;spacingLeft=6;spacingRight=6;"
            f"fontFamily=Inter;"
        )
        cells.append(
            f'        <mxCell id="{b.id}" value="{escape(val)}" style="{style}" vertex="1" parent="1">\n'
            f'          <mxGeometry x="{b.x}" y="{b.y}" width="{b.w}" height="{b.h}" as="geometry" />\n'
            "        </mxCell>"
        )

    for a in arrows:
        dashed = "1" if a.dashed else "0"
        style = (
            f"edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;"
            f"strokeColor={a.stroke};strokeWidth={a.stroke_width};dashed={dashed};"
            f"endArrow=classic;endFill=1;labelBackgroundColor=#FFFFFF;"
            f"fontColor={a.stroke};fontSize=12;fontStyle=1;"
        )
        (x1, y1), (x2, y2) = a.points[0], a.points[-1]
        cells.append(
            f'        <mxCell id="{a.id}" value="{escape(a.label)}" style="{style}" edge="1" parent="1">\n'
            '          <mxGeometry relative="1" as="geometry">\n'
            f'            <mxPoint x="{x1}" y="{y1}" as="sourcePoint" />\n'
            f'            <mxPoint x="{x2}" y="{y2}" as="targetPoint" />\n'
            "          </mxGeometry>\n"
            "        </mxCell>"
        )

    xml = f"""<mxfile host="app.diagrams.net" modified="2026-12-14T00:00:00.000Z" agent="MediLab" version="24.0.0">
  <diagram id="medilab-odoo-visual" name="Odoo Ecosystem Visual">
    <mxGraphModel dx="1680" dy="840" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{CANVAS_W}" pageHeight="{CANVAS_H}" math="0" shadow="0">
      <root>
        <mxCell id="0" />
        <mxCell id="1" parent="0" />
{chr(10).join(cells)}
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
"""
    path.write_text(xml, encoding="utf-8")


# -----------------------------------------------------------------------------
# SVG WRITER (Icon-driven, soft shadow, clean visual rhythm)
# -----------------------------------------------------------------------------
def render_icon(name: str, cx: float, cy: float, size: float, color: str) -> str:
    """Render a centered 24x24 minimalist stroke icon."""
    path_data = ICONS.get(name, "")
    if not path_data:
        return ""
    scale = size / 24.0
    tx = cx - size / 2.0
    ty = cy - size / 2.0
    return (
        f'  <g transform="translate({tx:.1f},{ty:.1f}) scale({scale:.3f})" '
        f'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
        f'stroke-linejoin="round" color="{color}">{path_data}</g>'
    )


def write_svg(path: Path, boxes: list[Box], arrows: list[Arrow]) -> None:
    """Write a crisp, high-impact visual SVG."""
    marker_colors = sorted({a.stroke for a in arrows})
    defs = [
        '    <filter id="cardShadow" x="-4%" y="-6%" width="108%" height="116%">\n'
        '      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0F172A" flood-opacity="0.06" />\n'
        "    </filter>"
    ]
    for col in marker_colors:
        mid = f"arr_{col.lstrip('#')}"
        defs.append(
            f'    <marker id="{mid}" viewBox="0 0 10 10" refX="8.5" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">\n'
            f'      <path d="M 0 1 L 9 5 L 0 9 z" fill="{col}" />\n'
            "    </marker>"
        )

    elems: list[str] = []
    elems.append(f'  <rect x="0" y="0" width="{CANVAS_W}" height="{CANVAS_H}" fill="#FFFFFF" />')

    # Clean Title
    elems.append(
        f'  <text x="{CANVAS_W // 2}" y="39" text-anchor="middle" '
        f'font-family="{FONT_FAMILY}" font-size="27" font-weight="800" fill="#0F172A">'
        "MediLab in the Odoo 20 Community Ecosystem</text>"
    )
    elems.append(
        f'  <text x="{CANVAS_W // 2}" y="64" text-anchor="middle" '
        f'font-family="{FONT_FAMILY}" font-size="14" font-weight="400" fill="#64748B">'
        "Custom MediLab submodules and the standard Odoo modules they build on</text>"
    )

    for b in boxes:
        dash = ' stroke-dasharray="7,5"' if b.dashed else ""
        filt = ' filter="url(#cardShadow)"' if b.shadow else ""
        elems.append(
            f'  <rect x="{b.x}" y="{b.y}" width="{b.w}" height="{b.h}" rx="{b.radius}" ry="{b.radius}" '
            f'fill="{b.fill}" stroke="{b.stroke}" stroke-width="{b.stroke_width}"{dash}{filt} />'
        )

        # Optional top accent strip for hero module cards
        if b.accent:
            elems.append(
                f'  <path d="M {b.x + b.radius} {b.y} H {b.x + b.w - b.radius} '
                f'A {b.radius} {b.radius} 0 0 1 {b.x + b.w} {b.y + b.radius} '
                f'V {b.y + 7} H {b.x} V {b.y + b.radius} '
                f'A {b.radius} {b.radius} 0 0 1 {b.x + b.radius} {b.y} Z" fill="{b.accent}" />'
            )

        if b.is_group:
            tx = b.x + 16
            if b.title_bottom:
                badge_y = b.y + b.h - 31
                ty = b.y + b.h - 15
            elif b.accent:
                # Hero module card with icon circle + title + subtle tag
                ic_x = b.x + 30
                ic_y = b.y + 34
                elems.append(
                    f'  <circle cx="{ic_x}" cy="{ic_y}" r="15" fill="{b.accent}" fill-opacity="0.12" />'
                )
                elems.append(render_icon(b.icon, ic_x, ic_y, 18, b.icon_color))
                elems.append(
                    f'  <text x="{b.x + 54}" y="{b.y + 39}" font-family="{FONT_FAMILY}" '
                    f'font-size="{b.title_size}" font-weight="800" fill="{b.title_color}">'
                    f"{escape(b.title)}</text>"
                )
                if b.subtitle:
                    pill_w = int(len(b.subtitle) * 6.8) + 18
                    px = b.x + b.w - pill_w - 16
                    elems.append(
                        f'  <rect x="{px}" y="{b.y + 23}" width="{pill_w}" height="22" rx="11" '
                        f'fill="{b.accent}" fill-opacity="0.12" />'
                    )
                    elems.append(
                        f'  <text x="{px + pill_w / 2}" y="{b.y + 38}" text-anchor="middle" '
                        f'font-family="{FONT_FAMILY}" font-size="11" font-weight="700" fill="{b.title_color}">'
                        f"{escape(b.subtitle)}</text>"
                    )
                continue
            else:
                badge_y = b.y + 9
                ty = b.y + 25

            if b.badge:
                bw = max(86, int(len(b.badge) * 7.5) + 18)
                elems.append(
                    f'  <rect x="{tx}" y="{badge_y}" width="{bw}" height="22" rx="5" fill="{b.badge_fill}" />'
                )
                elems.append(
                    f'  <text x="{tx + bw / 2}" y="{badge_y + 15}" text-anchor="middle" '
                    f'font-family="{FONT_FAMILY}" font-size="11" font-weight="700" fill="#FFFFFF">'
                    f"{escape(b.badge)}</text>"
                )
                tx += bw + 12
            elems.append(
                f'  <text x="{tx}" y="{ty}" font-family="{FONT_FAMILY}" '
                f'font-size="{b.title_size}" font-weight="700" fill="{b.title_color}">'
                f"{escape(b.title)}</text>"
            )
            continue

        # Hero chip card (sol_theme)
        if b.chips:
            ic_x = b.x + 30
            ic_y = b.y + 35
            elems.append(
                f'  <circle cx="{ic_x}" cy="{ic_y}" r="15" fill="{b.accent}" fill-opacity="0.12" />'
            )
            elems.append(render_icon(b.icon, ic_x, ic_y, 18, b.icon_color))
            elems.append(
                f'  <text x="{b.x + 54}" y="{b.y + 36}" font-family="{FONT_FAMILY}" '
                f'font-size="{b.title_size}" font-weight="800" fill="{b.title_color}">'
                f"{escape(b.title)}</text>"
            )
            elems.append(
                f'  <text x="{b.x + 54}" y="{b.y + 53}" font-family="{FONT_FAMILY}" '
                f'font-size="11" font-weight="600" fill="#64748B">{escape(b.subtitle)}</text>'
            )
            # Clean stacked visual pills
            py = b.y + 70
            for chip in b.chips:
                elems.append(
                    f'  <rect x="{b.x + 18}" y="{py}" width="{b.w - 36}" height="26" rx="13" '
                    'fill="#F0FDFA" stroke="#99F6E4" stroke-width="1.1" />'
                )
                elems.append(
                    f'  <text x="{b.x + b.w / 2}" y="{py + 17}" text-anchor="middle" '
                    f'font-family="{FONT_FAMILY}" font-size="11.8" font-weight="600" fill="#115E59">'
                    f"{escape(chip)}</text>"
                )
                py += 32
            continue

        # Horizontal compact pill (Core Engine row, h <= 40)
        if b.h <= 40:
            cx = b.x + b.w / 2
            cy = b.y + b.h / 2
            # Center icon + text as a unit
            tw = len(b.title) * 6.8
            start_x = cx - (tw + 24) / 2
            elems.append(render_icon(b.icon, start_x + 9, cy, 17, b.icon_color))
            elems.append(
                f'  <text x="{start_x + 26}" y="{cy + 4.5}" font-family="{FONT_FAMILY}" '
                f'font-size="{b.title_size}" font-weight="600" fill="{b.title_color}">'
                f"{escape(b.title)}</text>"
            )
            continue

        # Square/rectangular icon tile (MediLab feature tiles & Odoo base app tiles)
        cx = b.x + b.w / 2
        if b.subtitle:
            # Icon circle + Title + ultra-short 2-word tag
            elems.append(
                f'  <circle cx="{cx}" cy="{b.y + 24}" r="14" fill="{b.icon_color}" fill-opacity="0.10" />'
            )
            elems.append(render_icon(b.icon, cx, b.y + 24, 17, b.icon_color))
            elems.append(
                f'  <text x="{cx}" y="{b.y + 53}" text-anchor="middle" '
                f'font-family="{FONT_FAMILY}" font-size="{b.title_size}" font-weight="700" '
                f'fill="{b.title_color}">{escape(b.title)}</text>'
            )
            elems.append(
                f'  <text x="{cx}" y="{b.y + 69}" text-anchor="middle" '
                f'font-family="{FONT_FAMILY}" font-size="{b.sub_size}" fill="{b.text_color}">'
                f"{escape(b.subtitle)}</text>"
            )
        else:
            # Big clean icon + 1-word label tile
            elems.append(
                f'  <circle cx="{cx}" cy="{b.y + 34}" r="18" fill="{b.icon_color}" fill-opacity="0.11" />'
            )
            elems.append(render_icon(b.icon, cx, b.y + 34, 21, b.icon_color))
            elems.append(
                f'  <text x="{cx}" y="{b.y + 74}" text-anchor="middle" '
                f'font-family="{FONT_FAMILY}" font-size="{b.title_size}" font-weight="700" '
                f'fill="{b.title_color}">{escape(b.title)}</text>'
            )

    # Minimal footer strip
    ly = 776
    elems.append(
        f'  <line x1="48" y1="{ly - 4}" x2="88" y2="{ly - 4}" stroke="#047857" stroke-width="2.2" '
        'stroke-dasharray="6,4" marker-end="url(#arr_047857)" />'
    )
    elems.append(
        f'  <text x="98" y="{ly}" font-family="{FONT_FAMILY}" font-size="12" fill="#475569">'
        "Uses / depends on</text>"
    )
    elems.append(
        f'  <line x1="234" y1="{ly - 4}" x2="274" y2="{ly - 4}" stroke="#64748B" stroke-width="2.0" '
        'marker-end="url(#arr_64748B)" />'
    )
    elems.append(
        f'  <text x="284" y="{ly}" font-family="{FONT_FAMILY}" font-size="12" fill="#475569">'
        "Runs on Odoo Core</text>"
    )
    elems.append(
        f'  <rect x="426" y="{ly - 12}" width="24" height="15" rx="4" fill="#FFFFFF" '
        'stroke="#14B8A6" stroke-width="1.5" stroke-dasharray="4,3" />'
    )
    elems.append(
        f'  <text x="458" y="{ly}" font-family="{FONT_FAMILY}" font-size="12" fill="#475569">'
        "Optional standalone module (sol_theme)</text>"
    )
    elems.append(
        f'  <text x="1604" y="{ly}" text-anchor="end" font-family="{FONT_FAMILY}" font-size="12" '
        'font-weight="600" fill="#64748B">100% Odoo 20 Community · No Enterprise modules</text>'
    )

    # Render arrows on top
    for a in arrows:
        mid = f"arr_{a.stroke.lstrip('#')}"
        dash = ' stroke-dasharray="6,4"' if a.dashed else ""
        pts = " ".join(f"{x},{y}" for x, y in a.points)
        elems.append(
            f'  <polyline points="{pts}" fill="none" stroke="{a.stroke}" stroke-width="{a.stroke_width}"'
            f'{dash} marker-end="url(#{mid})" />'
        )
        if a.label and a.label_pos:
            lx, ly_pos = a.label_pos
            lw = max(56, int(len(a.label) * 7.4) + 20)
            elems.append(
                f'  <rect x="{lx - lw / 2}" y="{ly_pos - 12}" width="{lw}" height="23" rx="11.5" '
                f'fill="#FFFFFF" stroke="{a.stroke}" stroke-width="1.2" />'
            )
            elems.append(
                f'  <text x="{lx}" y="{ly_pos + 4}" text-anchor="middle" '
                f'font-family="{FONT_FAMILY}" font-size="11.8" font-weight="700" fill="{a.stroke}">'
                f"{escape(a.label)}</text>"
            )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS_W}" height="{CANVAS_H}" '
        f'viewBox="0 0 {CANVAS_W} {CANVAS_H}">\n'
        "  <defs>\n"
        f"{chr(10).join(defs)}\n"
        "  </defs>\n"
        f"{chr(10).join(elems)}\n"
        "</svg>\n"
    )
    path.write_text(svg, encoding="utf-8")


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    boxes, arrows = build_diagram()
    write_drawio(out_dir / "medilab-odoo-architecture.drawio", boxes, arrows)
    write_svg(out_dir / "medilab-odoo-architecture.svg", boxes, arrows)
    print(f"Wrote {out_dir / 'medilab-odoo-architecture.drawio'}")
    print(f"Wrote {out_dir / 'medilab-odoo-architecture.svg'}")


if __name__ == "__main__":
    main()
