"""Local CSV adapter tests. LibreOffice integration lives in test_office_roundtrip.py."""
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from desktop.office import read_document
from desktop.workbook import create_sample, csv_report


class WorkbookTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "源数据.csv"
        self.out = Path(tmp.name) / "报表.ods"

    def test_filter_group_totals_and_stable_order(self):
        create_sample(self.src)
        raw = self.src.read_bytes()
        r = csv_report(self.src, self.out, "地区", "金额", "100")
        self.assertEqual((r.input_rows, r.matched_rows, r.groups, r.total),
                         (5, 3, 2, Decimal("423.50")))
        self.assertEqual(self.src.read_bytes(), raw)
        doc = read_document(r.path)
        self.assertEqual(doc.sheets["汇总"], (
            ("地区", "记录数", "金额合计"), ("华东", "2", "220.50"),
            ("华南", "1", "203"), ("合计", "3", "423.50")))
        self.assertEqual(doc.sheets["明细"], (
            ("订单", "地区", "金额"), ("003", "华南", "203"),
            ("001", "华东", "120.50"), ("004", "华东", "100")))

    def test_quoted_data_stays_literal(self):
        self.src.write_text('id,group,amount\n001,"A,  B","1,000.10"\n'
                            '002,=1+2,1000.10\n003,X & Y,-2.10\n', encoding="utf8")
        r = csv_report(self.src, self.out, "group", "amount")
        self.assertEqual(r.total, Decimal("1998.10"))
        self.assertEqual(read_document(self.out).sheets["明细"][1:], (
            ("001", "A,  B", "1000.10"), ("002", "=1+2", "1000.10"),
            ("003", "X & Y", "-2.10")))
        with ZipFile(self.out) as z:
            xml = ET.fromstring(z.read("content.xml"))
        formulas = [v for elem in xml.iter() for k, v in elem.attrib.items() if k.endswith("}formula")]
        self.assertEqual(formulas, ["of:=SUM([.B2:.B4])", "of:=SUM([.C2:.C4])"])

    def test_no_matches(self):
        create_sample(self.src)
        r = csv_report(self.src, self.out, "地区", "金额", "9999")
        self.assertEqual((r.groups, r.matched_rows, r.total), (0, 0, 0))
        self.assertEqual(read_document(self.out).sheets["汇总"][-1], ("合计", "0", "0"))

    def test_non_numeric_cells_invalid_headers_and_malformed_csv(self):
        for bad in ["", "x,x,y\n", "X,Y\n", "x,y\nA,NaN", 'x,y\n"A,1',
                    'x,y\nA,"2,00"', "x,y\nA", "x,y\nA,1,1", "x,y\n,5", "x,y\nA,=1+2",
                    "x,y\nA,1.2345678", "x,y\nA,999999999999999\nB,200",
                    "x,y\nA,1\nB,0\nC,invalid"]:
            with self.subTest(bad=bad):
                self.src.write_text(bad, encoding="utf8")
                with self.assertRaises(ValueError):
                    csv_report(self.src, self.out, "x", "y", "100")
                self.assertFalse(self.out.exists())

    def test_cancel_before_commit(self):
        create_sample(self.src)
        checks = iter([False, False, True])
        with self.assertRaises(InterruptedError):
            csv_report(self.src, self.out, "地区", "金额", cancelled=lambda: next(checks))
        self.assertFalse(self.out.exists())

    def test_no_overwrite_or_extension_change(self):
        create_sample(self.src)
        self.out.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            csv_report(self.src, self.out, "地区", "金额")
        with self.assertRaises(ValueError):
            csv_report(self.src, self.src, "地区", "金额")
        self.assertEqual(self.out.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main(verbosity=2)
