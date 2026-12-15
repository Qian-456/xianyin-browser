"""Small local ODF adapter for selected Writer / Calc files. No automation or macros."""
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
from xml.dom import Node, minidom
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

_BASE = "urn:oasis:names:tc:opendocument:xmlns:"
_O, _T, _A = (_BASE + name + ":1.0" for name in ("office", "text", "table"))
_TYPES = {".odt": "application/vnd.oasis.opendocument.text",
          ".ods": "application/vnd.oasis.opendocument.spreadsheet"}
_LIMIT = 32 * 1024 * 1024
_MAX_ITEMS = 100_000


@dataclass(frozen=True)
class Document:
    paragraphs: tuple[str, ...]
    sheets: dict[str, tuple[tuple[str, ...], ...]]


def _type(path):
    if Path(path).suffix.lower() not in _TYPES:
        raise ValueError("Only ODT and ODS are supported")
    return _TYPES[Path(path).suffix.lower()]


def _archive(parts):
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        z.writestr("mimetype", parts["mimetype"], compress_type=ZIP_STORED)
        for name, data in parts.items():
            if name != "mimetype":
                z.writestr(name, data, compress_type=ZIP_DEFLATED)
    return stream.getvalue()


def _write_new(path, data):
    with Path(path).open("xb") as output:
        output.write(data)
    return Path(path)


def create_sample(path):
    mime = _type(path)
    if mime == _TYPES[".odt"]:
        body = ("<office:text><text:p>Project report</text:p>"
                "<text:p>Client: Blue Harbor</text:p>"
                "<text:p>Status: pending</text:p></office:text>")
    else:
        def row(a, b, number=False):
            attrs = f'office:value-type="float" office:value="{b}"' if number else 'office:value-type="string"'
            return (f'<table:table-row><table:table-cell office:value-type="string">'
                    f'<text:p>{a}</text:p></table:table-cell>'
                    f'<table:table-cell {attrs}>'
                    f'<text:p>{b}</text:p></table:table-cell></table:table-row>')
        body = ('<office:spreadsheet><table:table table:name="Orders">'
                '<table:table-column table:number-columns-repeated="2"/>'
                + row("Client", "Units") + row("Blue Harbor", "12", True)
                + row("Green Valley", "7", True) + '</table:table></office:spreadsheet>')
    content = (f'<office:document-content xmlns:office="{_O}" xmlns:text="{_T}" '
               f'xmlns:table="{_A}" office:version="1.2"><office:body>{body}'
               '</office:body></office:document-content>')
    manifest = (f'<manifest:manifest xmlns:manifest="{_BASE}manifest:1.0" manifest:version="1.2">'
                f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                '</manifest:manifest>')
    return _write_new(path, _archive({"mimetype": mime.encode(), "content.xml": content.encode(),
                                     "META-INF/manifest.xml": manifest.encode()}))


def _parts(path):
    mime = _type(path)
    try:
        with Path(path).open("rb") as src:
            raw = src.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise ValueError("ODF file too large")
        with ZipFile(BytesIO(raw)) as z:
            items = z.infolist()
            if len(items) > 1024 or sum(i.file_size for i in items) > _LIMIT:
                raise ValueError("ODF package too large")
            parts = {}
            for i in items:
                name = i.filename
                if (name in parts or ".." in PurePosixPath(name).parts or "\\" in name or
                        name.startswith("/") or i.flag_bits & 1 or
                        name.lower().startswith(("basic/", "scripts/")) or
                        name.lower().endswith("signatures.xml")):
                    raise ValueError("Unsupported ODF package")
                parts[name] = z.read(i)
    except (BadZipFile, NotImplementedError, EOFError) as exc:
        raise ValueError("Invalid ODF archive") from exc
    if (parts.get("mimetype") != mime.encode() or "content.xml" not in parts or
            "META-INF/manifest.xml" not in parts):
        raise ValueError("ODF type or package mismatch")
    return parts


def _count(node, name, namespace=_A):
    count = int(node.getAttributeNS(namespace, name) or 1)
    if not 1 <= count <= _MAX_ITEMS:
        raise ValueError("Unsupported ODF repetition count")
    return count


def _paragraph(node):
    chunks = []

    def visit(n):
        if n.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE):
            chunks.append(n.data)
        elif n.namespaceURI == _T and n.localName == "s":
            chunks.append(" " * _count(n, "c", _T))
        elif n.namespaceURI == _T and n.localName in ("tab", "line-break"):
            chunks.append("\t" if n.localName == "tab" else "\n")
        elif n.nodeType == Node.ELEMENT_NODE and n.namespaceURI == _T:
            for child in n.childNodes:
                visit(child)
    visit(node)
    return "".join(chunks)


def _parse(data, mime, old=None):
    """Return the structured view and (for one unambiguous match) the editable text node."""
    try:
        xml = data.decode("utf-8-sig")
        if "<!DOCTYPE" in xml or "\0" in xml:
            raise ValueError("Unsupported XML declaration")
        dom = minidom.parseString(xml)
    except (ExpatError, UnicodeError) as exc:
        raise ValueError("Invalid ODF XML") from exc
    # Account for compact whitespace runs before expanding them into Python strings.
    if sum(_count(n, "c", _T) for n in dom.getElementsByTagNameNS(_T, "s")) > _LIMIT:
        raise ValueError("Too much expanded ODF whitespace")
    kind = "text" if mime == _TYPES[".odt"] else "spreadsheet"
    bodies = dom.getElementsByTagNameNS(_O, kind)
    if len(bodies) != 1:
        raise ValueError("Missing or ambiguous ODF body")
    body = bodies[0]
    match = None

    def check(text, node, editable):
        nonlocal match
        if old is None or old not in text:
            return
        if (match or text.find(old, text.find(old) + 1) >= 0 or not editable or
                not node or len(node.childNodes) != 1 or
                node.firstChild.nodeType != Node.TEXT_NODE):
            raise ValueError("Ambiguous or unsupported target; select unique plain text")
        match = node.firstChild

    if kind == "text":
        paragraphs = []
        for p in body.getElementsByTagName("*"):
            if p.namespaceURI == _T and p.localName in ("p", "h"):
                text = _paragraph(p)
                check(text, p, True)
                paragraphs.append(text)
        return Document(tuple(paragraphs), {}), dom, match

    sheets = {}
    budget = _MAX_ITEMS
    remaining_text = _LIMIT
    for sheet in body.getElementsByTagNameNS(_A, "table"):
        name = sheet.getAttributeNS(_A, "name")
        if not name or name in sheets:
            raise ValueError("Invalid sheet name")
        rows = []
        for row in sheet.getElementsByTagNameNS(_A, "table-row"):
            times = _count(row, "number-rows-repeated")
            budget -= times
            if budget < 0:
                raise ValueError("Too many spreadsheet rows")
            values = []
            for cell in row.childNodes:
                if cell.namespaceURI != _A or cell.localName not in ("table-cell", "covered-table-cell"):
                    continue
                copies = _count(cell, "number-columns-repeated")
                budget -= times * copies
                if budget < 0:
                    raise ValueError("Too many spreadsheet cells")
                pars = [p for p in cell.childNodes if p.namespaceURI == _T and p.localName == "p"]
                text = "\n".join(_paragraph(p) for p in pars)
                if not text:
                    text = next((cell.getAttributeNS(_O, key) for key in
                                 ("string-value", "value", "date-value", "time-value", "boolean-value")
                                 if cell.hasAttributeNS(_O, key)), "")
                remaining_text -= len(text) * times * copies
                if remaining_text < 0:
                    raise ValueError("Too much expanded spreadsheet text")
                plain = (times == copies == 1 and cell.localName == "table-cell" and
                         cell.getAttributeNS(_O, "value-type") == "string" and
                         not cell.hasAttributeNS(_A, "formula") and
                         not cell.hasAttributeNS(_O, "string-value") and len(pars) == 1)
                check(text, pars[0] if pars else None, plain)
                values.extend([text] * copies)
            rows.extend([tuple(values)] * times)
        sheets[name] = tuple(rows)
    return Document((), sheets), dom, match


def read_document(path) -> Document:
    return _parse(_parts(path)["content.xml"], _type(path))[0]


def replace_once(source, destination, old, new):
    mime = _type(source)
    if mime != _type(destination):
        raise ValueError("ODF type conversion is not supported")
    if (not isinstance(old, str) or not isinstance(new, str) or
            not old or old == new or not new or new.strip() != new or "  " in new or
            re.search(r"[\x00-\x1f]", old + new)):
        raise ValueError("Expected distinct plain inline text")
    parts = _parts(source)
    before, dom, target = _parse(parts["content.xml"], mime, old)
    if target is None:
        raise ValueError("Target not found")
    target.data = target.data.replace(old, new, 1)
    parts["content.xml"] = dom.toxml(encoding="utf-8")
    after = _parse(parts["content.xml"], mime)[0]
    expected = Document(tuple(p.replace(old, new) for p in before.paragraphs),
                        {name: tuple(tuple(c.replace(old, new) for c in row) for row in rows)
                         for name, rows in before.sheets.items()})
    if after != expected:
        raise ValueError("ODF postcondition failed")
    return _write_new(destination, _archive(parts))
