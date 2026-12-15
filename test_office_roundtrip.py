"""Synthetic workbook -> headless LibreOffice -> independent XLSX inspection."""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import os
import statistics
import subprocess
import tempfile
import time
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from desktop.workbook import csv_report


def sheets(path):
    with ZipFile(path) as z:
        xml = lambda name: ET.fromstring(z.read(f"xl/{name}.xml"))
        strings = ["".join(x.itertext()) for x in xml("sharedStrings")]
        result = {}
        for i, sheet in enumerate(xml("workbook").findall(".//{*}sheet"), 1):
            cells = {}
            for c in xml(f"worksheets/sheet{i}").findall(".//{*}c"):
                value = c.findtext("{*}v")
                if c.get("t") == "s":
                    value = strings[int(value)]
                elif c.get("t", "n") == "n" and value is not None:
                    value = Decimal(value)
                cells[c.get("r")] = (value, c.findtext("{*}f"))
            result[sheet.get("name")] = cells
        return result


class RealCalc(unittest.TestCase):
    def test_new_report(self):
        binary = Path(os.environ.get("ProgramFiles", "")) / "LibreOffice/program/soffice.com"
        if not binary.is_file():
            self.skipTest("LibreOffice not installed")
        start = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "input.csv"
            sample = ("单号,地区,金额\n" + "".join(
                f"{i:05d},{'华东' if i % 2 else '华南'},{i}.25\n" for i in range(1000)))
            src.write_bytes(sample.encode("utf-8-sig"))
            durations = []
            for repeat in range(5):
                report = root / f"out{repeat}.ods"
                tick = time.perf_counter()
                result = csv_report(src, report, "地区", "金额", "500.25")
                durations.append((time.perf_counter() - tick) * 1000)
                self.assertEqual((result.input_rows, result.matched_rows), (1000, 500))
            self.assertEqual(src.read_bytes(), sample.encode("utf-8-sig"))
            tick = time.perf_counter()
            run = subprocess.run([str(binary), "-env:UserInstallation=" + (root / "profile").as_uri(),
                                  "--headless", "--norestore", "--convert-to", "xlsx",
                                  "--outdir", tmp, str(report)],
                                 capture_output=True, timeout=90)
            converted_ms = (time.perf_counter() - tick) * 1000
            self.assertEqual(run.returncode, 0)
            actual = sheets(report.with_suffix(".xlsx"))
            self.assertEqual(list(actual), ["汇总", "明细"])
            summary, detail = actual["汇总"], actual["明细"]
            self.assertEqual(summary["A2"], ("华东", None))
            self.assertEqual(summary["C2"], (Decimal("187562.50"), None))
            self.assertEqual(summary["A3"], ("华南", None))
            self.assertEqual(summary["C3"], (Decimal("187312.50"), None))
            self.assertEqual(summary["B4"], (500, "SUM(B2:B3)"))
            self.assertEqual(summary["C4"], (374875, "SUM(C2:C3)"))
            self.assertNotIn("A502", detail)
            for i in range(500):
                self.assertEqual(detail[f"A{i+2}"], (f"{999-i:05d}", None))
                self.assertEqual(detail[f"B{i+2}"], ("华南" if i % 2 else "华东", None))
                self.assertEqual(detail[f"C{i+2}"], (Decimal(999-i) + Decimal(".25"), None))
            print(start.isoformat(), datetime.now(timezone.utc).isoformat())
            print("1,000 rows; build ms:", [round(t, 2) for t in durations],
                  "median ms:", round(statistics.median(durations), 2),
                  "one fresh profile conversion ms:", round(converted_ms, 2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
