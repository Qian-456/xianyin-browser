"""Synthetic Writer and Calc file tests. This suite does not launch LibreOffice."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_STORED

from desktop import office


class OdfTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.writer = office.create_sample(self.root / "report.odt")
        self.calc = office.create_sample(self.root / "sales.ods")

    def modified(self, src, old, new):
        parts = office._parts(src)
        self.assertIn(old, parts["content.xml"])
        parts["content.xml"] = parts["content.xml"].replace(old, new, 1)
        output = self.root / ("altered" + src.suffix)
        output.write_bytes(office._archive(parts))
        return output

    def test_writer_and_calc_new_copies(self):
        for source in (self.writer, self.calc):
            with self.subTest(source=source):
                expected = source.read_bytes()
                dest = self.root / ("new" + source.suffix)
                replacement = "新港 & Western <South>"
                result = office.replace_once(source, dest, "Blue Harbor", replacement)
                self.assertEqual(source.read_bytes(), expected)
                self.assertEqual(result, dest)
                with ZipFile(dest) as z:
                    self.assertIsNone(z.testzip())
                    self.assertEqual(z.namelist()[0], "mimetype")
                    self.assertEqual(z.getinfo("mimetype").compress_type, ZIP_STORED)
                    with ZipFile(source) as z0:
                        self.assertEqual(z.read("META-INF/manifest.xml"), z0.read("META-INF/manifest.xml"))
                doc = office.read_document(dest)
                if source == self.writer:
                    self.assertEqual(doc.paragraphs, ("Project report", "Client: " + replacement,
                                                      "Status: pending"))
                else:
                    self.assertEqual(doc.sheets, {"Orders": (("Client", "Units"),
                                                             (replacement, "12"),
                                                             ("Green Valley", "7"))})

    def test_no_overwrite_and_no_conversion(self):
        expected = self.writer.read_bytes()
        with self.assertRaises(FileExistsError):
            office.create_sample(self.writer)
        with self.assertRaises(FileExistsError):
            office.replace_once(self.writer, self.writer, "Blue Harbor", "anywhere")
        self.assertEqual(self.writer.read_bytes(), expected)
        dest = self.root / "changed.ods"
        with self.assertRaises(ValueError):
            office.replace_once(self.writer, dest, "Blue Harbor", "anywhere")
        self.assertFalse(dest.exists())

    def test_refuse_missing_repeated_or_non_text(self):
        for old in ("Blue", "12", "Green Valley", "Unknown"):
            with self.subTest(old=old):
                src = self.modified(self.calc, b"Green Valley", b"Green Valley Blue")
                dest = self.root / "changed.ods"
                if old == "Green Valley":
                    src = self.modified(self.calc, b'<table:table-cell office:value-type="string">'
                                        b'<text:p>Green Valley',
                                        b'<table:table-cell table:formula="of:=A2" '
                                        b'office:value-type="string"><text:p>Green Valley')
                with self.assertRaises(ValueError):
                    office.replace_once(src, dest, old, "Other")
                self.assertFalse(dest.exists())

    def test_cells_and_rows_with_repetition(self):
        src = self.modified(self.calc, b"<table:table-row>", b'<table:table-row table:number-rows-repeated="2">')
        rows = office.read_document(src).sheets["Orders"]
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0], rows[1])
        with self.assertRaises(ValueError):
            office.replace_once(src, self.root / "edited.ods", "Client", "Customer")
        src = self.modified(self.calc, b"<table:table-cell ", b'<table:table-cell table:number-columns-repeated="999999999" ')
        with self.assertRaises(ValueError):
            office.read_document(src)

    def test_oversize_expansion(self):
        source = self.modified(self.calc, b'<table:table-cell ',
                               b'<table:table-cell table:number-columns-repeated="50000" ')
        with patch.object(office, "_LIMIT", 50000), self.assertRaises(ValueError):
            office.read_document(source)

    def test_uneditable_rich_text(self):
        src = self.modified(self.writer, b"Blue Harbor", b"<text:span>Blue</text:span><text:s/>Harbor")
        self.assertEqual(office.read_document(src).paragraphs[1], "Client: Blue Harbor")
        with self.assertRaises(ValueError):
            office.replace_once(src, self.root / "changed.odt", "Blue Harbor", "Other")

    def test_invalid_archive(self):
        bad = self.root / "bad.ods"
        for raw in (b"not a zip", self.writer.read_bytes()):
            bad.write_bytes(raw)
            with self.assertRaises(ValueError):
                office.read_document(bad)
        dtd = self.modified(self.writer, b"<office:document-content", b"<!DOCTYPE test><office:document-content")
        with self.assertRaises(ValueError):
            office.read_document(dtd)


if __name__ == "__main__":
    unittest.main(verbosity=2)
