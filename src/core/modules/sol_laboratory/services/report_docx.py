"""Reads and fills the data bindings of report DOCX files. A binding is a content control whose tag names it, such as
medilab:customer_name, in the body, a header or a footer. MediLab fills each binding from business records and locks
it, and reads the bindings back to check that a saved document still prints the values of the records."""

import hashlib
import io
import re
import zipfile

from lxml import etree
from PIL import Image, UnidentifiedImageError

from odoo.addons.sol_laboratory.constants.report_templates import BINDING_TAG_PREFIX
from odoo.addons.sol_laboratory.services.report_stamp import (
    BOX_HEIGHT_TWIPS,
    BOX_WIDTH_TWIPS,
    MARKER_HALF_POINTS,
    MARKER_PREFIX,
    START_MARKER_DIGITS,
    START_MARKER_PREFIX,
    start_marker,
)

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
PACKAGE_RELATIONSHIPS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
IMAGE_RELATIONSHIP = f"{R}/image"
# Only the body holds pictures: its relationships are the ones filled.
BODY = "word/document.xml"
BODY_RELATIONSHIPS = "word/_rels/document.xml.rels"
CONTENT_TYPES_PART = "[Content_Types].xml"
# The picture formats a signature is stored in, by what Pillow calls them, with their file extension and media type.
IMAGE_FORMATS = {"PNG": ("png", "image/png"), "JPEG": ("jpeg", "image/jpeg")}
# The room a signature takes, in English Metric Units: 50 by 20 mm.
SIGNATURE_BOX = (1800000, 720000)
# The room the laboratory's logo takes in the letterhead: 22 by 22 mm.
LOGO_BOX = (792000, 792000)
# The room a QR code takes: 25 by 25 mm.
QR_BOX = (900000, 900000)
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
# The parts of a document that print text: its body, headers and footers.
TEXT_PARTS = re.compile(r"word/(document|header\d*|footer\d*)\.xml\Z")
# The largest part read, uncompressed, so a crafted file cannot exhaust memory.
MAX_PART_SIZE = 50 * 1024 * 1024
# Neither the editor nor the template author can delete a locked binding or change its text.
LOCKED = "sdtContentLocked"
# A4 with 2 cm margins, in twentieths of a point.
PAGE = {"w": "11906", "h": "16838"}
MARGIN = "1134"
# The width between the margins, which the columns of a table share.
CONTENT_WIDTH = 9638
START_MARKER_PATTERN = re.compile(rf"{START_MARKER_PREFIX}[0-9A-F]{{{START_MARKER_DIGITS}}}")
LABEL_WIDTH = 3000
# The column of the letterhead holding the logo.
LOGO_WIDTH = 1400
# The column of a document's head holding its QR code.
QR_WIDTH = 1800
HEADER_FILL = "D9D9D9"
TITLE_SIZE = "32"
CENTER = "center"
RIGHT = "right"
# How many approvers sign side by side before the next row.
SIGNERS_PER_ROW = 3
CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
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
DOCUMENT_RELATIONSHIPS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
    'Target="styles.xml"/>'
    "</Relationships>"
)
# The font, size and line spacing every paragraph starts from.
STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f'<w:styles xmlns:w="{W}"><w:docDefaults>'
    '<w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" '
    'w:eastAsia="Arial"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:after="60" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
    "</w:docDefaults></w:styles>"
)


class ReportDocumentInvalid(Exception):
    """The file is not a DOCX document MediLab can read."""


def paragraph(text, bold=False, align=None):
    """A block of a block binding: one paragraph."""
    return ("paragraph", text, bold, align)


def table(header, rows, widths=None, aligns=None):
    """A block of a block binding: a bordered table with a shaded header row. widths shares the page width between
    the columns by weight and aligns names each column's alignment; without them the columns are equal and
    left-aligned."""
    return ("table", list(header), [list(row) for row in rows], widths, aligns)


def details(rows):
    """A block of a block binding: label and value pairs, one per line, without borders."""
    return ("details", [list(row) for row in rows])


def signatures(signers):
    """A block of a block binding: each signer's level over the room to sign and the signer's name, side by side. A
    signer is (level, name), or (level, name, picture) with the signature to print in that room: its bytes, or its key
    in the images fill() gets, or (level, name, picture, signed_on) with the signing time printed under the name."""
    return ("signatures", [tuple(signer) for signer in signers])


def signature_box(marker):
    """A block of a block binding: the empty box of a report's own signatures, with its marker in tiny white text at
    its top left corner."""
    return ("signature_box", marker)


def picture(data, box=QR_BOX):
    """A block of a block binding: a PNG or JPEG picture within the room box gives, in English Metric Units."""
    return ("picture", data, box)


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


def fill(docx, values, images=None, leave_out_empty=False):
    """The document with each binding named in values holding its value, locked: a text for a scalar binding, a list
    of paragraph(), table(), details(), signatures() and signature_box() blocks for a block binding. images gives the
    bytes of each picture a signatures() block names by a key. With leave_out_empty, a binding that prints nothing is
    left out with its line: the table row whose bindings all print nothing, the heading right before a block binding,
    or the paragraph whose bindings all print nothing and whose other text is only their label."""
    parts = _parts(docx)
    media = _Media(images or {})
    marker = start_marker(hashlib.sha256(docx).hexdigest())
    for filename, root in parts.items():
        empty, approvers, boxes = [], [], []
        for name, control in list(_controls(root)):
            if name in values:
                _set(control, values[name], media if filename == BODY else None)
                if leave_out_empty and not _prints(values[name]):
                    empty.append(control)
                kinds = set() if isinstance(values[name], str) else {item[0] for item in values[name]}
                if "signatures" in kinds:
                    approvers.append(control)
                if "signature_box" in kinds:
                    boxes.append(control)
        for control in empty:
            _leave_out(control, empty)
        for control in boxes:
            _mark_signing_start(control, approvers, marker)
    _number_drawings(parts.values())
    return _write(docx, parts, media)


def with_signatures_on_new_page(docx):
    """The document with a new page starting where fill() marked the start of its approvers and of the box of its
    signatures, so they print on one page."""
    parts = _parts(docx)
    line = next(_start_marker_lines(parts[BODY]), None)
    if line is not None:
        _keep_with_next(line).addnext(etree.Element(_w("pageBreakBefore")))
    return _write(docx, parts)


def signing_marker(docx):
    """The marker fill() printed where the approvers and the box of the document's signatures start, or None when the
    document has none."""
    line = next(_start_marker_lines(_parts(docx)[BODY]), None)
    return _text(line) if line is not None else None


def box_bottom_margin(docx):
    """The bottom margin, in points, of the pages of the section printing the box of the document's signatures."""
    in_section = False
    for node in _parts(docx)[BODY].iter(_w("t"), _w("sectPr")):
        if node.tag == _w("t"):
            in_section = in_section or (node.text or "").startswith(MARKER_PREFIX)
        elif in_section:
            # A section's properties end it: in its last paragraph, or at the end of the body for the last one.
            margin = node.find("w:pgMar", NS)
            return int(margin.get(_w("bottom"), "0")) / 20 if margin is not None else 0.0
    return 0.0


def with_block(docx, name, label):
    """The document with a block binding under its heading at the end of its body, when it has none of that name."""
    parts = _parts(docx)
    if any(found == name for root in parts.values() for found, _control in _controls(root)):
        return docx
    body = parts[BODY].find("w:body", NS)
    section = body.find("w:sectPr", NS)
    for element in (_paragraph(label, bold=True), _control(name, _paragraph(f"[{label}]"))):
        if section is not None:
            section.addprevious(element)
        else:
            body.append(element)
    return _write(docx, parts)


def starter(title, letterhead, number, labels, sections, logo=None, head=(), picture_binding=None):
    """A first template: the laboratory's letterhead, the logo beside its lines when logo holds a PNG or JPEG picture,
    over a rule, then the title over the document's number and the scalar bindings of head, each after its label on a
    line of its own and, when picture_binding names a (block binding, label) pair, that binding at their right, then
    each other scalar binding beside its label, then the
    sections in order, every binding locked against deletion. number and the items of labels and head are (binding
    name, label) pairs. A section is ("block", name, label) for a block binding under its heading, ("plain", name, label)
    for a block binding without a heading, or ("line", name, label) for a scalar binding after its label on a
    right-aligned line."""
    body = etree.Element(_w("body"))
    media = _Media({})
    body.append(_letterhead(letterhead, logo, media))
    body.append(_rule())
    body.append(_paragraph(title, bold=True, align=CENTER, size=TITLE_SIZE))
    if picture_binding:
        body.append(_head_with_picture([_bound_line(name, label) for name, label in (number, *head)], *picture_binding))
    else:
        for name, label in (number, *head):
            body.append(_bound_line(name, label, align=CENTER))
    body.append(_paragraph(""))
    widths = [LABEL_WIDTH, CONTENT_WIDTH - LABEL_WIDTH]
    grid = _grid(widths)
    for name, label in labels:
        line = etree.SubElement(grid, _w("tr"))
        _cell(line, widths[0]).append(_paragraph(label, bold=True))
        value = _paragraph("")
        value.append(_control(name, _run(f"[{label}]")))
        _cell(line, widths[1]).append(value)
    body.append(grid)
    for kind, name, label in sections:
        if kind == "line":
            body.append(_bound_line(name, label, align=RIGHT))
            continue
        if kind == "block":
            body.append(_paragraph(""))
            body.append(_paragraph(label, bold=True))
        body.append(_control(name, _paragraph(f"[{label}]", align=RIGHT if kind == "plain" else None)))
    section = etree.SubElement(body, _w("sectPr"))
    etree.SubElement(section, _w("pgSz"), {_w(key): value for key, value in PAGE.items()})
    etree.SubElement(section, _w("pgMar"), {_w(side): MARGIN for side in ("top", "right", "bottom", "left")})
    document = etree.Element(_w("document"), nsmap={"w": W})
    document.append(body)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", PACKAGE_RELATIONSHIPS)
        archive.writestr("word/_rels/document.xml.rels", DOCUMENT_RELATIONSHIPS)
        archive.writestr("word/styles.xml", STYLES)
        archive.writestr("word/document.xml", _xml(document))
    return _write(buffer.getvalue(), {BODY: document}, media) if media.pictures else buffer.getvalue()


def with_block_after(docx, name, label, after):
    """The document with a block binding in a paragraph of its own right after the paragraph holding the binding named
    after, or at the end of its body when it has none, when it has no binding of that name."""
    parts = _parts(docx)
    if any(found == name for root in parts.values() for found, _control in _controls(root)):
        return docx
    control = _control(name, _paragraph(f"[{label}]", align=RIGHT))
    anchor = next((found_control for found, found_control in _controls(parts[BODY]) if found == after), None)
    if anchor is not None:
        # A scalar binding sits in a paragraph, a block binding holds its own.
        next(anchor.iterancestors(_w("p")), anchor).addnext(control)
    else:
        body = parts[BODY].find("w:body", NS)
        section = body.find("w:sectPr", NS)
        if section is not None:
            section.addprevious(control)
        else:
            body.append(control)
    return _write(docx, parts)


def _head_with_picture(lines, name, label):
    """The lines of a document's head beside a block binding at their right, such as its QR code."""
    widths = [CONTENT_WIDTH - QR_WIDTH, QR_WIDTH]
    grid = _grid(widths)
    row = etree.SubElement(grid, _w("tr"))
    cell = _middle(_cell(row, widths[0]))
    for line in lines:
        cell.append(line)
    _middle(_cell(row, widths[1])).append(_control(name, _paragraph(f"[{label}]", align=RIGHT)))
    return grid


def _number_drawings(roots):
    """Gives every drawing of the document its own id, as the format requires, counting through its parts."""
    for number, properties in enumerate((found for root in roots for found in root.iter(f"{{{WP}}}docPr")), 1):
        properties.set("id", str(number))


def _letterhead(lines, logo, media):
    """The laboratory's lines, its name in bold, beside the logo when it prints."""
    widths = [LOGO_WIDTH, CONTENT_WIDTH - LOGO_WIDTH]
    picture = _picture(logo, media, LOGO_BOX, "Logo", align=None) if logo else None
    grid = _grid(widths if picture is not None else [CONTENT_WIDTH])
    row = etree.SubElement(grid, _w("tr"))
    if picture is not None:
        _middle(_cell(row, widths[0])).append(picture)
    cell = _middle(_cell(row, widths[-1] if picture is not None else CONTENT_WIDTH))
    for index, line in enumerate(lines or [""]):
        cell.append(_paragraph(line, bold=not index))
    return grid


def _middle(cell):
    etree.SubElement(cell.find("w:tcPr", NS), _w("vAlign"), {_w("val"): "center"})
    return cell


def _rule():
    """An empty paragraph ruled underneath, which ends the letterhead."""
    line = etree.Element(_w("p"))
    borders = etree.SubElement(etree.SubElement(line, _w("pPr")), _w("pBdr"))
    etree.SubElement(
        borders, _w("bottom"), {_w("val"): "single", _w("sz"): "12", _w("space"): "1", _w("color"): "auto"}
    )
    return line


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
    if BODY not in parts:
        raise ReportDocumentInvalid("The file has no document body.")
    return parts


def _write(docx, parts, media=None):
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(docx)) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        added = media.files(source) if media and media.pictures else {}
        for info in source.infolist():
            if info.filename in added:
                continue
            data = _xml(parts[info.filename]) if info.filename in parts else source.read(info)
            target.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        for filename, data in added.items():
            target.writestr(filename, data, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


class _Media:
    """The pictures a filled body prints, each stored once, with the relationship that names it."""

    def __init__(self, images):
        # The bytes of the pictures the blocks name by a key.
        self.images = images
        # Relationship id of each picture, by its file name in the package.
        self.pictures = {}
        self._data = {}
        self._types = {}

    def add(self, data):
        """The relationship id and the size of the picture, or None when the bytes are no picture MediLab prints."""
        try:
            with Image.open(io.BytesIO(data)) as picture:
                extension, media_type = IMAGE_FORMATS[picture.format or ""]
                size = picture.size
        except (UnidentifiedImageError, KeyError, OSError, ValueError):
            return None
        # Named by its bytes, so a picture the document already holds, such as the logo of its letterhead, keeps its
        # file and relationship.
        digest = hashlib.sha256(data).hexdigest()[:16]
        filename = f"word/media/medilab-{digest}.{extension}"
        self._data[filename] = data
        self._types[extension] = media_type
        return self.pictures.setdefault(filename, f"rIdMedilab{digest}"), size

    def files(self, source):
        """The parts to add to or replace in the package: the pictures, the body's relationships naming them and the
        content types of their formats."""
        names = source.namelist()
        relationships = (
            etree.fromstring(source.read(BODY_RELATIONSHIPS))
            if BODY_RELATIONSHIPS in names
            else etree.fromstring(f'<Relationships xmlns="{PACKAGE_RELATIONSHIPS_NS}"/>')
        )
        known = {relationship.get("Id") for relationship in relationships}
        for filename, relationship_id in self.pictures.items():
            if relationship_id not in known:
                etree.SubElement(
                    relationships,
                    f"{{{PACKAGE_RELATIONSHIPS_NS}}}Relationship",
                    {"Id": relationship_id, "Type": IMAGE_RELATIONSHIP, "Target": filename.removeprefix("word/")},
                )
        types = etree.fromstring(source.read(CONTENT_TYPES_PART))
        declared = {default.get("Extension", "").lower() for default in types}
        for extension, media_type in self._types.items():
            if extension not in declared:
                etree.SubElement(
                    types, f"{{{CONTENT_TYPES_NS}}}Default", {"Extension": extension, "ContentType": media_type}
                )
        return {
            **{filename: data for filename, data in self._data.items() if filename not in names},
            BODY_RELATIONSHIPS: _xml(relationships),
            CONTENT_TYPES_PART: _xml(types),
        }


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
        if not len(content):
            # A table cell must keep a paragraph.
            content.append(_paragraph(""))
    else:
        text = value if isinstance(value, str) else " ".join(_text(_block(item)) for item in value)
        content.append(_run(text, style))


def _mark_signing_start(box, approvers, marker):
    """Marks where the box of a report's signatures starts with the lines above it: its heading and, when only lines
    without a binding print between them, the approvers and their heading. The lines stay with what follows them, and
    the marker shows in the converted PDF which page they start on."""
    if box.getparent() is None:
        return
    first = _with_heading(box)
    above = first.getprevious()
    while above is not None and above.tag == _w("p") and not _is_start_marker(above) and not any(_controls(above)):
        above = above.getprevious()
    if above is not None and any(above is control for control in approvers):
        first = _with_heading(above)
    line = first
    while line is not box:
        if line.tag == _w("p"):
            _keep_with_next(line)
        line = line.getnext()
    marked = first.getprevious()
    if marked is None or not _is_start_marker(marked):
        first.addprevious(_marker_line(marker))


def _is_start_marker(line):
    """Whether the element is a line fill() made of a start marker alone: a paragraph outside every content control,
    so no value of a binding is taken for it."""
    return (
        line.tag == _w("p")
        and START_MARKER_PATTERN.fullmatch(_text(line)) is not None
        and next(line.iterancestors(_w("sdt")), None) is None
    )


def _start_marker_lines(root):
    return (line for line in root.iter(_w("p")) if _is_start_marker(line))


def _with_heading(control):
    """The heading right above the block binding, or the binding itself without one."""
    above = control.getprevious()
    return above if above is not None and _is_heading(above) else control


def _keep_with_next(line):
    """Keeps the paragraph on the page of what follows it, and returns the property that does."""
    properties = line.find("w:pPr", NS)
    if properties is None:
        properties = etree.Element(_w("pPr"))
        line.insert(0, properties)
    kept = properties.find("w:keepNext", NS)
    if kept is None:
        # The format orders a paragraph's properties: only its style comes before this one.
        kept = etree.Element(_w("keepNext"))
        properties.insert(1 if properties.find("w:pStyle", NS) is not None else 0, kept)
    return kept


def _marker_line(text):
    """A paragraph of the marker alone, in tiny white text."""
    line = etree.Element(_w("p"))
    properties = etree.SubElement(line, _w("pPr"))
    etree.SubElement(properties, _w("keepNext"))
    etree.SubElement(
        properties, _w("spacing"), {_w("before"): "0", _w("after"): "0", _w("line"): "240", _w("lineRule"): "auto"}
    )
    run = etree.SubElement(line, _w("r"))
    style = etree.SubElement(run, _w("rPr"))
    etree.SubElement(style, _w("color"), {_w("val"): "FFFFFF"})
    etree.SubElement(style, _w("sz"), {_w("val"): str(MARKER_HALF_POINTS)})
    etree.SubElement(run, _w("t")).text = text
    return line


def _prints(value):
    return bool(value.strip()) if isinstance(value, str) else bool(value)


def _leave_out(control, empty):
    """Removes the line of a binding that prints nothing, unless another binding of that line prints something."""
    if control.getparent() is None:
        return
    row = next(control.iterancestors(_w("tr")), None)
    if row is not None:
        if row.getparent() is not None and all(found in empty for _name, found in _controls(row)):
            grid = row.getparent()
            grid.remove(row)
            if grid.find("w:tr", NS) is None and grid.getparent() is not None:
                grid.getparent().remove(grid)
        return
    if _is_block(_content(control)):
        heading = control.getprevious()
        if heading is not None and _is_heading(heading):
            heading.getparent().remove(heading)
        control.getparent().remove(control)
        return
    line = next(control.iterancestors(_w("p")), None)
    if line is None or line.getparent() is None or not all(found in empty for _name, found in _controls(line)):
        return
    if not _own_text(line) or _own_text(line).endswith(":"):
        line.getparent().remove(line)


def _is_heading(element):
    """Whether the element is a paragraph of bold text alone, without a binding."""
    if element.tag != _w("p") or next(_controls(element), None) is not None or not _text(element):
        return False
    return all(_bold(run) for run in element.iter(_w("r")) if _text(run))


def _bold(run):
    """Whether the run is bold: it has a bold property that does not turn bold off."""
    bold = run.find("w:rPr/w:b", NS)
    return bold is not None and bold.get(_w("val"), "true").lower() not in ("false", "0", "off")


def _own_text(line):
    """The paragraph's text outside its bindings; the text of another content control counts as its own."""
    texts = []
    for node in line.iter(_w("t")):
        ancestors = []
        for ancestor in node.iterancestors():
            if ancestor is line:
                break
            ancestors.append(ancestor)
        if not any(ancestor.tag == _w("sdt") and _is_binding(ancestor) for ancestor in ancestors):
            texts.append(node.text or "")
    return "".join(texts).strip()


def _is_binding(control):
    tag = control.find("w:sdtPr/w:tag", NS)
    return tag is not None and tag.get(_w("val"), "").startswith(BINDING_TAG_PREFIX)


def _block(item, media=None):
    kind, *values = item
    if kind == "paragraph":
        return _paragraph(*values)
    if kind == "details":
        return _details(*values)
    if kind == "signatures":
        return _signatures(values[0], media)
    if kind == "signature_box":
        return _signature_box(*values)
    if kind == "picture":
        data, box = values
        printed = _picture(data, media, box, "QR", align=RIGHT) if media and data else None
        return printed if printed is not None else _paragraph("")
    return _table(*values)


def _table(header, rows, widths, aligns):
    widths = _shares(widths or [1] * len(header))
    aligns = aligns or [None] * len(header)
    grid = _grid(widths, borders=True)
    line = etree.SubElement(grid, _w("tr"))
    etree.SubElement(etree.SubElement(line, _w("trPr")), _w("tblHeader"))
    for cell, width in zip(header, widths, strict=True):
        _cell(line, width, fill=HEADER_FILL).append(_paragraph(cell, bold=True, align=CENTER))
    for row in rows:
        line = etree.SubElement(grid, _w("tr"))
        for cell, width, align in zip(row, widths, aligns, strict=True):
            _cell(line, width).append(_paragraph(cell, align=align))
    return grid


def _details(rows):
    widths = [LABEL_WIDTH, CONTENT_WIDTH - LABEL_WIDTH]
    grid = _grid(widths)
    for label, value in rows:
        line = etree.SubElement(grid, _w("tr"))
        _cell(line, widths[0]).append(_paragraph(label, bold=True))
        _cell(line, widths[1]).append(_paragraph(value))
    return grid


def _signatures(signers, media=None):
    widths = _shares([1] * min(len(signers), SIGNERS_PER_ROW))
    grid = _grid(widths)
    for start in range(0, len(signers), SIGNERS_PER_ROW):
        line = etree.SubElement(grid, _w("tr"))
        etree.SubElement(etree.SubElement(line, _w("trPr")), _w("cantSplit"))
        for (level, name, *rest), width in zip(signers[start : start + SIGNERS_PER_ROW], widths, strict=False):
            cell = _cell(line, width)
            cell.append(_paragraph(level, bold=True, align=CENTER))
            data = rest[0] if rest else None
            if media and isinstance(data, str):
                data = media.images.get(data)
            signed = _picture(data, media) if data and media else None
            if signed is not None:
                cell.append(signed)
            else:
                # The room a handwritten signature takes.
                for _line in range(3):
                    cell.append(_paragraph(""))
            cell.append(_paragraph(name, bold=True, align=CENTER))
            if len(rest) > 1 and rest[1]:
                cell.append(_paragraph(rest[1], align=CENTER))
    return grid


def _picture(data, media, box=SIGNATURE_BOX, name="Signature", align: str | None = CENTER):
    """A paragraph printing the picture within the room, a signature's unless box says otherwise, or None when it
    cannot print."""
    stored = media.add(data)
    if not stored:
        return None
    relationship_id, (width, height) = stored
    scale = min(box[0] / max(width, 1), box[1] / max(height, 1))
    size = {"cx": str(int(width * scale)), "cy": str(int(height * scale))}
    line = _paragraph("", align=align)
    drawing = etree.SubElement(etree.SubElement(line, _w("r")), _w("drawing"))
    inline = etree.SubElement(
        drawing, f"{{{WP}}}inline", {"distT": "0", "distB": "0", "distL": "0", "distR": "0"}, nsmap={"wp": WP}
    )
    etree.SubElement(inline, f"{{{WP}}}extent", size)
    etree.SubElement(inline, f"{{{WP}}}docPr", {"id": "1", "name": name})
    graphic = etree.SubElement(inline, f"{{{A}}}graphic", nsmap={"a": A})
    data_node = etree.SubElement(graphic, f"{{{A}}}graphicData", {"uri": PIC})
    picture = etree.SubElement(data_node, f"{{{PIC}}}pic", nsmap={"pic": PIC})
    properties = etree.SubElement(picture, f"{{{PIC}}}nvPicPr")
    etree.SubElement(properties, f"{{{PIC}}}cNvPr", {"id": "0", "name": name})
    etree.SubElement(properties, f"{{{PIC}}}cNvPicPr")
    fill_node = etree.SubElement(picture, f"{{{PIC}}}blipFill")
    etree.SubElement(fill_node, f"{{{A}}}blip", {f"{{{R}}}embed": relationship_id}, nsmap={"r": R})
    etree.SubElement(etree.SubElement(fill_node, f"{{{A}}}stretch"), f"{{{A}}}fillRect")
    shape = etree.SubElement(picture, f"{{{PIC}}}spPr")
    transform = etree.SubElement(shape, f"{{{A}}}xfrm")
    etree.SubElement(transform, f"{{{A}}}off", {"x": "0", "y": "0"})
    etree.SubElement(transform, f"{{{A}}}ext", size)
    etree.SubElement(etree.SubElement(shape, f"{{{A}}}prstGeom", {"prst": "rect"}), f"{{{A}}}avLst")
    return line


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


def _shares(weights):
    """The page width shared between columns by weight, in twentieths of a point."""
    return [CONTENT_WIDTH * weight // sum(weights) for weight in weights]


def _grid(widths, borders=False):
    grid = etree.Element(_w("tbl"))
    properties = etree.SubElement(grid, _w("tblPr"))
    etree.SubElement(properties, _w("tblW"), {_w("w"): "5000", _w("type"): "pct"})
    if borders:
        lines = etree.SubElement(properties, _w("tblBorders"))
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            etree.SubElement(
                lines, _w(side), {_w("val"): "single", _w("sz"): "4", _w("space"): "0", _w("color"): "auto"}
            )
    etree.SubElement(properties, _w("tblLayout"), {_w("type"): "fixed"})
    margins = etree.SubElement(properties, _w("tblCellMar"))
    for side, space in (("top", "40"), ("left", "80"), ("bottom", "40"), ("right", "80")):
        etree.SubElement(margins, _w(side), {_w("w"): space, _w("type"): "dxa"})
    columns = etree.SubElement(grid, _w("tblGrid"))
    for width in widths:
        etree.SubElement(columns, _w("gridCol"), {_w("w"): str(width)})
    return grid


def _cell(line, width, fill=None):
    cell = etree.SubElement(line, _w("tc"))
    properties = etree.SubElement(cell, _w("tcPr"))
    etree.SubElement(properties, _w("tcW"), {_w("w"): str(width), _w("type"): "dxa"})
    if fill:
        etree.SubElement(properties, _w("shd"), {_w("val"): "clear", _w("color"): "auto", _w("fill"): fill})
    return cell


def _bound_line(name, label, align=None):
    """A paragraph holding a scalar binding after its label."""
    line = _paragraph(f"{label}: ", align=align)
    line.append(_control(name, _run(f"[{label}]")))
    return line


def _paragraph(text, bold=False, align=None, size=None):
    line = etree.Element(_w("p"))
    if align:
        etree.SubElement(etree.SubElement(line, _w("pPr")), _w("jc"), {_w("val"): align})
    if text:
        line.append(_run(text, bold=bold, size=size))
    return line


def _run(text, style=None, bold=False, size=None):
    run = etree.Element(_w("r"))
    if style is not None:
        run.append(etree.fromstring(etree.tostring(style)))
    elif bold or size:
        properties = etree.SubElement(run, _w("rPr"))
        if bold:
            etree.SubElement(properties, _w("b"))
        if size:
            etree.SubElement(properties, _w("sz"), {_w("val"): size})
            etree.SubElement(properties, _w("szCs"), {_w("val"): size})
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
