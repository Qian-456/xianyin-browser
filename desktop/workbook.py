"""Build a filtered Calc report from one explicitly selected UTF-8 CSV."""
from collections import defaultdict
import csv
from dataclasses import dataclass
from decimal import Decimal
from io import StringIO
from pathlib import Path
import re
from xml.sax.saxutils import escape

from .office import _A, _BASE, _O, _T, _archive, _write_new


@dataclass(frozen=True)
class Report:
    path: Path
    input_rows: int
    matched_rows: int
    groups: int
    total: Decimal


def create_sample(path):
    """Example for csv_report(src, dst, '地区', '金额', '100')."""
    if Path(path).suffix.lower() != ".csv":
        raise ValueError("请选择 CSV 文件名")
    data = ("订单,地区,金额\r\n001,华东,120.50\r\n002,华北,49.90\r\n"
            "003,华南,203\r\n004,华东,100\r\n005,华南,-15\r\n")
    return _write_new(path, data.encode("utf-8-sig"))


def _number(text):
    raw = str(text).strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,6})?", raw):
        raise ValueError("金额需要十进制数字，最多六位小数")
    value = Decimal(raw.replace(",", ""))
    if len(value.as_tuple().digits) > 15:
        raise ValueError("数值超出 Calc 精度")
    return value


def _text(text):
    # All imported labels, including text that starts with '=', stay literal.
    if len(text) > 32767:
        raise ValueError("单元格文本过长")
    body = re.sub(r" +", lambda m: f'<text:s text:c="{len(m[0])}"/>', escape(text))
    return f'<table:table-cell office:value-type="string"><text:p>{body}</text:p></table:table-cell>'


def _numeric(value, formula=""):
    number = format(Decimal(value), "f")
    attr = f' table:formula="of:={formula}"' if formula else ""
    return (f'<table:table-cell office:value-type="float" office:value="{number}"{attr}>'
            f'<text:p>{number}</text:p></table:table-cell>')


def _row(cells, header=False):
    style = ' table:style-name="Header"' if header else ""
    return f'<table:table-row{style}>' + "".join(cells) + "</table:table-row>"


def _sheet(name, labels, rows):
    cols = len(labels)
    return (f'<table:table table:name="{name}"><table:table-column table:style-name="Wide" '
            f'table:number-columns-repeated="{cols}"/>'
            + _row((_text(t) for t in labels), header=True) + "".join(rows) + "</table:table>")


def _package(summary, details):
    mime = "application/vnd.oasis.opendocument.spreadsheet"
    content = f"""<office:document-content xmlns:office="{_O}" xmlns:text="{_T}"
        xmlns:table="{_A}" xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2"
        xmlns:style="{_BASE}style:1.0" xmlns:fo="{_BASE}xsl-fo-compatible:1.0" office:version="1.2">
        <office:automatic-styles>
            <style:style style:name="Wide" style:family="table-column">
                <style:table-column-properties style:column-width="4cm"/>
            </style:style>
            <style:style style:name="Header" style:family="table-row">
                <style:table-row-properties style:background-color="#dbeafe"/>
            </style:style>
        </office:automatic-styles>
        <office:body><office:spreadsheet>{summary}{details}</office:spreadsheet></office:body>
        </office:document-content>""".encode()
    if len(content) > 30 * 1024**2:
        raise ValueError("报表过大，请拆分处理")
    manifest = (f'<manifest:manifest xmlns:manifest="{_BASE}manifest:1.0" manifest:version="1.2">'
                f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                '</manifest:manifest>')
    return _archive({"mimetype": mime.encode(), "content.xml": content,
                     "META-INF/manifest.xml": manifest.encode()})


def _check(cancelled):
    if cancelled():
        raise InterruptedError("已取消报表生成")


def csv_report(source, destination, group_by, amount, minimum=None, *, cancelled=lambda: False):
    """Filter amount >= minimum, sort descending, then group. Never overwrite an output.

    Group statistics are snapshots. The final row recalculates the two summary totals.
    Amounts must be in a single unit. No silent dropping of invalid or ambiguous rows.
    """
    source, destination = Path(source), Path(destination)
    if source.suffix.lower() != ".csv" or destination.suffix.lower() != ".ods":
        raise ValueError("需要 CSV 输入和 ODS 输出")
    if destination.exists():
        raise FileExistsError("请新建 ODS，不能覆盖原文件")
    _check(cancelled)
    floor = None if minimum is None else _number(minimum)
    limit = 4 * 1024**2
    with source.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError("CSV 文件超过 4 MiB，请拆分处理")
    text = data.decode("utf-8-sig")
    if re.search(r"[\x00-\x09\x0b\x0c\x0e-\x1f\ufffe\uffff]", text):
        raise ValueError("CSV 含不支持的控制字符")
    records = []
    totals = defaultdict(lambda: [0, Decimal(0)])
    count = 0
    reader = csv.reader(StringIO(text, newline=""), strict=True)
    try:
        labels = [label.strip() for label in next(reader, [])]
        if (not 2 <= len(labels) <= 128 or not all(labels) or len(set(labels)) != len(labels)
                or group_by == amount or group_by not in labels or amount not in labels
                or any("\n" in t or "\r" in t for t in labels)):
            raise ValueError("请检查表头和所选分组列、金额列，列名不能重复")
        group_idx, amount_idx = labels.index(group_by), labels.index(amount)
        for row in reader:
            if not row:
                continue
            count += 1
            if count % 128 == 0:
                _check(cancelled)
            if (len(row) != len(labels) or not row[group_idx].strip() or
                    any("\n" in v or "\r" in v for v in row)):
                raise ValueError(f"CSV 第 {reader.line_num} 行列数异常、分组为空或有多行字段")
            try:
                number = _number(row[amount_idx])
            except ValueError as exc:
                raise ValueError(f"CSV 第 {reader.line_num} 行金额无效") from exc
            if floor is not None and number < floor:
                continue
            records.append((number, row))
            entry = totals[row[group_idx]]
            entry[0] += 1
            entry[1] += number
            if (len(records) + 1) * (len(labels) + 1) + (len(totals) + 2) * 4 > 100_000:
                raise ValueError("超出单份报表容量，请拆分处理")
    except csv.Error as exc:
        raise ValueError(f"CSV 第 {reader.line_num} 行格式无效") from exc

    _check(cancelled)
    records.sort(key=lambda item: item[0], reverse=True)
    groups = sorted(totals.items(), key=lambda item: (-item[1][1], item[0]))
    summary_rows = []
    total = Decimal(0)
    for name, (n, subtotal) in groups:
        total += subtotal
        _number(subtotal)
        summary_rows.append(_row((_text(name), _numeric(n), _numeric(subtotal))))
    _number(total)

    def total_cell(col, n):
        return _numeric(n, f"SUM([.{col}2:.{col}{len(groups) + 1}])" if groups else "")

    summary_rows.append(_row((_text("合计"), total_cell("B", len(records)), total_cell("C", total))))
    summary = _sheet("汇总", (group_by, "记录数", amount + "合计"), summary_rows)
    details = _sheet("明细", labels,
                     (_row(_numeric(number) if j == amount_idx else _text(value)
                           for j, value in enumerate(row)) for number, row in records))
    package = _package(summary, details)
    _check(cancelled)
    _write_new(destination, package)
    return Report(destination, count, len(records), len(groups), total)
