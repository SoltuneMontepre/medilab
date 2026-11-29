"""Reads and fills the data bindings of report DOCX files. A binding is a content control whose tag names it, such as
medilab:customer_name, in the body, a header or a footer. MediLab fills each binding from business records and locks
it, and reads the bindings back to check that a saved document still prints the values of the records."""

import io
import re
import zipfile
from typing import cast

from lxml import etree
from PIL import Image

from odoo.addons.sol_laboratory.constants.report_templates import BINDING_TAG_PREFIX
from odoo.addons.sol_laboratory.services.report_stamp import BOX_HEIGHT_TWIPS, BOX_WIDTH_TWIPS, MARKER_HALF_POINTS

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
BODY_PART = "word/document.xml"
BODY_RELATIONSHIPS = "word/_rels/document.xml.rels"
CONTENT_TYPES_PART = "[Content_Types].xml"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
RELATIONSHIPS = "http://schemas.openxmlformats.org/package/2006/relationships"
IMAGE_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
DRAWING_NS = {
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
# A signature image prints 1.2 cm high and at most 4 cm wide, in EMU.
SIGNATURE_HEIGHT_EMU = 432000
SIGNATURE_MAX_WIDTH_EMU = 1440000
# Ids of the drawings MediLab adds, far above those an editor gives.
DRAWING_ID_BASE = 90000
# The parts of a document that print text: its body, headers and footers.
TEXT_PARTS = re.compile(r"word/(document|header\d*|footer\d*)\.xml\Z")
# The largest part read, uncompressed, so a crafted file cannot exhaust memory.
MAX_PART_SIZE = 50 * 1024 * 1024
# Neither the editor nor the template author can delete a locked binding or change its text.
LOCKED = "sdtContentLocked"
# A4 with 2 cm margins, in twentieths of a point.
PAGE = {"w": "11906", "h": "16838"}
MARGIN = "1134"
CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
PACKAGE_RELATIONSHIPS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/>'
    "</Relationships>"
)


class ReportDocumentInvalid(Exception):
    """The file is not a DOCX document MediLab can read."""


def paragraph(text, bold=False):
    """A block of a block binding: one paragraph."""
    return ("paragraph", text, bold)


def table(header, rows):
    """A block of a block binding: a table with a bold header row."""
    return ("table", list(header), [list(row) for row in rows])


def signature(text, image_key):
    """A block of a block binding: a signature image, named by its key in the images fill() gets, above its text. The
    image prints only in the document's body; elsewhere, or without the image, only the text prints."""
    return ("signature", text, image_key)


def signature_box(marker):
    """A block of a block binding: the empty box of a report's own signatures, with its marker in tiny white text at
    its top left corner."""
    return ("signature_box", marker)


def bindings(docx):
    """The text each binding of the document prints, by binding name, once per content control: a name used twice has
    two texts. Whitespace is collapsed, as the editor may wrap and split the text it keeps."""
    found = {}
    for root in _parts(docx).values():
        for name, control in _controls(root):
            found.setdefault(name, []).append(_text(_content(control)))
    return found


def block_bindings(docx):
    """The names of the bindings placed as paragraphs of their own, which can hold paragraphs and tables."""
    return {name for root in _parts(docx).values() for name, control in _controls(root) if _is_block(_content(control))}


def fill(docx, values, images=None):
    """The document with each binding named in values holding its value, locked: a text for a scalar binding, a list
    of paragraph(), table(), signature() and signature_box() blocks for a block binding. images gives the PNG of each
    signature() image key."""
    parts = _parts(docx)
    media = _Media(docx, images or {})
    for part_name, root in parts.items():
        for name, control in list(_controls(root)):
            if name in values:
                _set(control, values[name], media if part_name == BODY_PART else None)
    return _write(docx, parts, media)


def with_block(docx, name, label):
    """The document with a block binding under its heading at the end of its body, when it has none of that name."""
    parts = _parts(docx)
    if any(found == name for root in parts.values() for found, _control in _controls(root)):
        return docx
    body = parts[BODY_PART].find("w:body", NS)
    section = body.find("w:sectPr", NS)
    for element in (_paragraph(label, bold=True), _control(name, _paragraph(f"[{label}]"))):
        if section is not None:
            section.addprevious(element)
        else:
            body.append(element)
    return _write(docx, parts)


def starter(title, labels, block_labels):
    """A first template: the title, then each scalar binding after its label, then each block binding under its
    heading, every binding locked against deletion."""
    body = etree.Element(_w("body"))
    body.append(_paragraph(title, bold=True))
    for name, label in labels.items():
        line = _paragraph(f"{label}: ")
        line.append(_control(name, _run(f"[{label}]")))
        body.append(line)
    for name, label in block_labels.items():
        body.append(_paragraph(label, bold=True))
        body.append(_control(name, _paragraph(f"[{label}]")))
    section = etree.SubElement(body, _w("sectPr"))
    etree.SubElement(section, _w("pgSz"), {_w(key): value for key, value in PAGE.items()})
    etree.SubElement(section, _w("pgMar"), {_w(side): MARGIN for side in ("top", "right", "bottom", "left")})
    document = etree.Element(_w("document"), nsmap={"w": W})
    document.append(body)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", PACKAGE_RELATIONSHIPS)
        archive.writestr("word/document.xml", _xml(document))
    return buffer.getvalue()


def _w(name):
    return f"{{{W}}}{name}"


def _parts(docx):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    try:
        with zipfile.ZipFile(io.BytesIO(docx)) as archive:
            parts = {}
            for info in archive.infolist():
                if not TEXT_PARTS.fullmatch(info.filename):
                    continue
                if info.file_size > MAX_PART_SIZE:
                    raise ReportDocumentInvalid(f"{info.filename} is too large.")
                parts[info.filename] = etree.fromstring(archive.read(info), parser)
    except (zipfile.BadZipFile, etree.XMLSyntaxError, KeyError, ValueError) as error:
        raise ReportDocumentInvalid(str(error)) from None
    if "word/document.xml" not in parts:
        raise ReportDocumentInvalid("The file has no document body.")
    return parts


def _write(docx, parts, media=None):
    buffer = io.BytesIO()
    added = media.files() if media else {}
    with zipfile.ZipFile(io.BytesIO(docx)) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            if info.filename in added:
                continue
            data = _xml(parts[info.filename]) if info.filename in parts else source.read(info)
            target.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        for name, data in added.items():
            target.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


class _Media:
    """The images fill() adds to the document's body: each one a part, a relationship of the body and the PNG type."""

    def __init__(self, docx, images):
        self.docx = docx
        self.images = images
        self.used = {}
        self.drawings = 0

    def relationship(self, key):
        """The relationship id of the image of the key, or None when there is no such image."""
        if not self.images.get(key):
            return None
        if key not in self.used:
            self.used[key] = f"rIdMediLabSignature{len(self.used) + 1}"
        return self.used[key]

    def files(self):
        if not self.used:
            return {}
        with zipfile.ZipFile(io.BytesIO(self.docx)) as archive:
            names = set(archive.namelist())
            types = archive.read(CONTENT_TYPES_PART) if CONTENT_TYPES_PART in names else CONTENT_TYPES.encode()
            relationships = archive.read(BODY_RELATIONSHIPS) if BODY_RELATIONSHIPS in names else None
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        root = (
            etree.fromstring(relationships, parser)
            if relationships
            else etree.Element(f"{{{RELATIONSHIPS}}}Relationships", nsmap=cast("dict", {None: RELATIONSHIPS}))
        )
        for old in [item for item in root if item.get("Id") in self.used.values()]:
            root.remove(old)
        files = {}
        for key, relationship in self.used.items():
            target = f"media/{relationship}.png"
            files[f"word/{target}"] = self.images[key]
            etree.SubElement(
                root, f"{{{RELATIONSHIPS}}}Relationship", {"Id": relationship, "Type": IMAGE_TYPE, "Target": target}
            )
        files[BODY_RELATIONSHIPS] = _xml(root)
        content_types = etree.fromstring(types, parser)
        if not any((item.get("Extension") or "").lower() == "png" for item in content_types):
            etree.SubElement(
                content_types, f"{{{CONTENT_TYPES_NS}}}Default", {"Extension": "png", "ContentType": "image/png"}
            )
        files[CONTENT_TYPES_PART] = _xml(content_types)
        return files


def _xml(root):
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _controls(root):
    # Outer controls first; a binding inside another binding's content is replaced with it.
    for control in root.iter(_w("sdt")):
        tag = control.find("w:sdtPr/w:tag", NS)
        name = tag.get(_w("val"), "") if tag is not None else ""
        if name.startswith(BINDING_TAG_PREFIX):
            yield name.removeprefix(BINDING_TAG_PREFIX), control


def _content(control):
    content = control.find("w:sdtContent", NS)
    if content is None:
        content = etree.SubElement(control, _w("sdtContent"))
    return content


def _is_block(content):
    return any(child.tag in (_w("p"), _w("tbl")) for child in content)


def _text(element):
    lines = list(element.iter(_w("p"))) or [element]
    return " ".join(" ".join("".join(node.text or "" for node in line.iter(_w("t"))).split()) for line in lines).strip()


def _set(control, value, media=None):
    properties = control.find("w:sdtPr", NS)
    for old in properties.findall("w:lock", NS) + properties.findall("w:showingPlcHdr", NS):
        properties.remove(old)
    etree.SubElement(properties, _w("lock"), {_w("val"): LOCKED})
    content = _content(control)
    block = _is_block(content)
    style = content.find(".//w:rPr", NS)
    for child in list(content):
        content.remove(child)
    if block:
        for element in [_paragraph(value)] if isinstance(value, str) else [_block(item, media) for item in value]:
            content.append(element)
    else:
        text = value if isinstance(value, str) else " ".join(_text(_block(item)) for item in value)
        content.append(_run(text, style))


def _block(item, media=None):
    kind, *values = item
    if kind == "paragraph":
        return _paragraph(*values)
    if kind == "signature":
        text, image_key = values
        return _signature(text, image_key, media)
    if kind == "signature_box":
        return _signature_box(*values)
    header, rows = values
    grid = etree.Element(_w("tbl"))
    properties = etree.SubElement(grid, _w("tblPr"))
    etree.SubElement(properties, _w("tblW"), {_w("w"): "5000", _w("type"): "pct"})
    borders = etree.SubElement(properties, _w("tblBorders"))
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        etree.SubElement(borders, _w(side), {_w("val"): "single", _w("sz"): "4", _w("space"): "0", _w("color"): "auto"})
    columns = etree.SubElement(grid, _w("tblGrid"))
    for _column in header:
        etree.SubElement(columns, _w("gridCol"), {_w("w"): str(9638 // max(len(header), 1))})
    for cells, bold in [(header, True)] + [(row, False) for row in rows]:
        line = etree.SubElement(grid, _w("tr"))
        for cell in cells:
            column = etree.SubElement(line, _w("tc"))
            column.append(_paragraph(cell, bold))
    return grid


def _signature(text, image_key, media):
    # One paragraph: the image, a line break and the text, so the text reads back as the paragraph's text.
    line = etree.Element(_w("p"))
    relationship = media.relationship(image_key) if media else None
    if relationship:
        image = media.images[image_key]
        width, height = _image_size(image)
        run = etree.SubElement(line, _w("r"))
        media.drawings += 1
        run.append(_drawing(relationship, width, height, media.drawings))
        etree.SubElement(run, _w("br"))
    line.append(_run(text))
    return line


def _image_size(image):
    # In EMU: 1.2 cm high, at most 4 cm wide, keeping the image's proportions.
    with Image.open(io.BytesIO(image)) as opened:
        pixels_wide, pixels_high = opened.size
    height = SIGNATURE_HEIGHT_EMU
    width = round(height * pixels_wide / max(pixels_high, 1))
    if width > SIGNATURE_MAX_WIDTH_EMU:
        width, height = SIGNATURE_MAX_WIDTH_EMU, round(SIGNATURE_MAX_WIDTH_EMU * pixels_high / max(pixels_wide, 1))
    return width, height


def _drawing(relationship, width, height, number):
    wp, a, pic = (f"{{{DRAWING_NS[name]}}}" for name in ("wp", "a", "pic"))
    drawing = etree.Element(_w("drawing"), nsmap={"wp": DRAWING_NS["wp"], "a": DRAWING_NS["a"]})
    inline = etree.SubElement(drawing, f"{wp}inline", {"distT": "0", "distB": "0", "distL": "0", "distR": "0"})
    etree.SubElement(inline, f"{wp}extent", {"cx": str(width), "cy": str(height)})
    picture_id = str(DRAWING_ID_BASE + number)
    etree.SubElement(inline, f"{wp}docPr", {"id": picture_id, "name": f"Signature {number}"})
    graphic = etree.SubElement(inline, f"{a}graphic")
    data = etree.SubElement(graphic, f"{a}graphicData", {"uri": DRAWING_NS["pic"]})
    picture = etree.SubElement(data, f"{pic}pic", nsmap={"pic": DRAWING_NS["pic"]})
    names = etree.SubElement(picture, f"{pic}nvPicPr")
    etree.SubElement(names, f"{pic}cNvPr", {"id": picture_id, "name": f"signature-{number}.png"})
    etree.SubElement(names, f"{pic}cNvPicPr")
    fill = etree.SubElement(picture, f"{pic}blipFill")
    etree.SubElement(fill, f"{a}blip", {f"{{{DRAWING_NS['r']}}}embed": relationship}, nsmap={"r": DRAWING_NS["r"]})
    etree.SubElement(etree.SubElement(fill, f"{a}stretch"), f"{a}fillRect")
    shape = etree.SubElement(picture, f"{pic}spPr")
    transform = etree.SubElement(shape, f"{a}xfrm")
    etree.SubElement(transform, f"{a}off", {"x": "0", "y": "0"})
    etree.SubElement(transform, f"{a}ext", {"cx": str(width), "cy": str(height)})
    etree.SubElement(etree.SubElement(shape, f"{a}prstGeom", {"prst": "rect"}), f"{a}avLst")
    return drawing


def _signature_box(marker):
    # A one-cell table of the box's size; the marker is the only text, so the stamp covers everything printed in it.
    grid = etree.Element(_w("tbl"))
    properties = etree.SubElement(grid, _w("tblPr"))
    etree.SubElement(properties, _w("tblW"), {_w("w"): str(BOX_WIDTH_TWIPS), _w("type"): "dxa"})
    etree.SubElement(properties, _w("tblLayout"), {_w("type"): "fixed"})
    borders = etree.SubElement(properties, _w("tblBorders"))
    for side in ("top", "left", "bottom", "right"):
        etree.SubElement(borders, _w(side), {_w("val"): "single", _w("sz"): "4", _w("space"): "0", _w("color"): "auto"})
    etree.SubElement(etree.SubElement(grid, _w("tblGrid")), _w("gridCol"), {_w("w"): str(BOX_WIDTH_TWIPS)})
    row = etree.SubElement(grid, _w("tr"))
    etree.SubElement(
        etree.SubElement(row, _w("trPr")), _w("trHeight"), {_w("val"): str(BOX_HEIGHT_TWIPS), _w("hRule"): "exact"}
    )
    cell = etree.SubElement(row, _w("tc"))
    etree.SubElement(etree.SubElement(cell, _w("tcPr")), _w("tcW"), {_w("w"): str(BOX_WIDTH_TWIPS), _w("type"): "dxa"})
    line = etree.SubElement(cell, _w("p"))
    etree.SubElement(
        etree.SubElement(line, _w("pPr")),
        _w("spacing"),
        {_w("before"): "0", _w("after"): "0", _w("line"): "240", _w("lineRule"): "auto"},
    )
    run = etree.SubElement(line, _w("r"))
    style = etree.SubElement(run, _w("rPr"))
    etree.SubElement(style, _w("color"), {_w("val"): "FFFFFF"})
    etree.SubElement(style, _w("sz"), {_w("val"): str(MARKER_HALF_POINTS)})
    node = etree.SubElement(run, _w("t"))
    node.text = marker
    return grid


def _paragraph(text, bold=False):
    line = etree.Element(_w("p"))
    if text:
        line.append(_run(text, bold=bold))
    return line


def _run(text, style=None, bold=False):
    run = etree.Element(_w("r"))
    if style is not None:
        run.append(etree.fromstring(etree.tostring(style)))
    elif bold:
        etree.SubElement(etree.SubElement(run, _w("rPr")), _w("b"))
    node = etree.SubElement(run, _w("t"))
    node.text = text
    node.set(XML_SPACE, "preserve")
    return run


def _control(name, element):
    control = etree.Element(_w("sdt"))
    properties = etree.SubElement(control, _w("sdtPr"))
    etree.SubElement(properties, _w("tag"), {_w("val"): BINDING_TAG_PREFIX + name})
    etree.SubElement(properties, _w("lock"), {_w("val"): "sdtLocked"})
    etree.SubElement(control, _w("sdtContent")).append(element)
    return control
