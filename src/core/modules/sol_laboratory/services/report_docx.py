"""Reads and fills the data bindings of report DOCX files. A binding is a content control whose tag names it, such as
medilab:customer_name, in the body, a header or a footer. MediLab fills each binding from business records and locks
it, and reads the bindings back to check that a saved document still prints the values of the records."""

import io
import re
import zipfile

from lxml import etree

from odoo.addons.sol_laboratory.constants.report_templates import BINDING_TAG_PREFIX

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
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
LABEL_WIDTH = 3000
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
    '<w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman" '
    'w:eastAsia="Times New Roman"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:rPrDefault>'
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
    """A block of a block binding: each signer's level over the room to sign and the signer's name, side by side."""
    return ("signatures", [tuple(signer) for signer in signers])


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


def fill(docx, values):
    """The document with each binding named in values holding its value, locked: a text for a scalar binding, a list
    of paragraph() and table() blocks for a block binding."""
    parts = _parts(docx)
    for root in parts.values():
        for name, control in list(_controls(root)):
            if name in values:
                _set(control, values[name])
    return _write(docx, parts)


def starter(title, letterhead, number, labels, sections):
    """A first template: the laboratory's letterhead, the title over the document's number, each other scalar
    binding beside its label, then the sections in order, every binding locked against deletion. number and the items
    of labels are (binding name, label) pairs. A section is ("block", name, label) for a block binding under its
    heading, or ("line", name, label) for a scalar binding after its label on a right-aligned line."""
    body = etree.Element(_w("body"))
    for index, line in enumerate(letterhead):
        body.append(_paragraph(line, bold=not index))
    body.append(_paragraph(""))
    body.append(_paragraph(title, bold=True, align=CENTER, size=TITLE_SIZE))
    body.append(_bound_line(*number, align=CENTER))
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
        body.append(_paragraph(""))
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
        archive.writestr("word/_rels/document.xml.rels", DOCUMENT_RELATIONSHIPS)
        archive.writestr("word/styles.xml", STYLES)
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


def _write(docx, parts):
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(docx)) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            data = _xml(parts[info.filename]) if info.filename in parts else source.read(info)
            target.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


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


def _set(control, value):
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
        for element in [_paragraph(value)] if isinstance(value, str) else [_block(item) for item in value]:
            content.append(element)
    else:
        text = value if isinstance(value, str) else " ".join(_text(_block(item)) for item in value)
        content.append(_run(text, style))


def _block(item):
    kind, *values = item
    if kind == "paragraph":
        return _paragraph(*values)
    if kind == "details":
        return _details(*values)
    if kind == "signatures":
        return _signatures(*values)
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


def _signatures(signers):
    widths = _shares([1] * min(len(signers), SIGNERS_PER_ROW))
    grid = _grid(widths)
    for start in range(0, len(signers), SIGNERS_PER_ROW):
        line = etree.SubElement(grid, _w("tr"))
        etree.SubElement(etree.SubElement(line, _w("trPr")), _w("cantSplit"))
        for (level, name), width in zip(signers[start : start + SIGNERS_PER_ROW], widths, strict=False):
            cell = _cell(line, width)
            cell.append(_paragraph(level, bold=True, align=CENTER))
            # The room a handwritten signature takes.
            for _line in range(3):
                cell.append(_paragraph(""))
            cell.append(_paragraph(name, bold=True, align=CENTER))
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
