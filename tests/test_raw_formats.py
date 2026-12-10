"""Boundary checks for raw-layer parsers: preserve cells rather than normalize."""

import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

for _folder in ("data_build", "training", "webapp/server"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / _folder))
from raw_formats import csv_table, dbf_table, xlsx_tables


class RawReadersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_csv_header_collisions_quotes_missing_and_extra_cells(self):
        path = self.root / "input.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("rows.csv", '\ufeffX,x,,X__2\r\n"a\nb",c\r\nx,y,z,w,extra\r\n'.encode())
        table = csv_table(path, "rows.csv")
        self.assertEqual(table.headers, ("X", "x__2", "column_3", "X__2__2"))
        self.assertEqual([c.original_name for c in table.columns], ["X", "x", "", "X__2"])
        first, second = list(table.records)
        self.assertEqual(first.row_number, 2)
        self.assertEqual(first.values, ("a\nb", "c", None, None))
        self.assertEqual(first.metadata["line_end"], 3)
        self.assertEqual(second.metadata["extra_values"], ["extra"])

    def test_csv_detects_non_utf8_after_small_prefix(self):
        path = self.root / "latin.csv"
        path.write_bytes(b"name\n" + b"a" * 70000 + b"\n\xe9\n")
        table = csv_table(path)
        self.assertEqual(table.metadata["encoding"], "latin1")
        self.assertEqual(list(table.records)[1].values, ("é",))

    def test_xlsx_sparse_cells_date_serial_rich_text_and_formula(self):
        path = self.root / "workbook.xlsx"
        ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><workbookPr date1904="1"/><sheets><sheet name="First" sheetId="1" r:id="r1"/><sheet name="Second" sheetId="2" r:id="r2"/></sheets></workbook>')
            archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/><Relationship Id="r2" Target="/xl/worksheets/sheet2.xml"/></Relationships>')
            archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}"><si><t>name</t></si><si><r><t xml:space="preserve"> A </t></r><r><t>B</t></r><rPh><t>ignored</t></rPh></si></sst>')
            archive.writestr("xl/styles.xml", f'<styleSheet xmlns="{ns}"><numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/></numFmts></styleSheet>')
            archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns}"><dimension ref="A1:D3"/><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>date</t></is></c><c r="D1" t="inlineStr"><is><t>calc</t></is></c></row><row r="3"><c r="A3" t="s"><v>1</v></c><c r="B3"/><c r="C3" s="1"><v>44561</v></c><c r="D3"><f>SUM(A2:A2)</f><v>42</v></c></row></sheetData></worksheet>')
            archive.writestr("xl/worksheets/sheet2.xml", f'<worksheet xmlns="{ns}"><dimension ref="A1:A2"/><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>x</t></is></c></row><row r="2"><c r="A2"><v>007</v></c></row></sheetData></worksheet>')
        first, second = list(xlsx_tables(path))
        self.assertTrue(first.metadata["date1904"])
        record = list(first.records)[0]
        self.assertEqual(record.row_number, 3)
        self.assertEqual(record.values, (" A B", "", "44561", "42"))
        self.assertEqual(record.metadata["cells"]["A3"]["stored_value"], "1")
        self.assertEqual(record.metadata["cells"]["D3"]["formula"], "SUM(A2:A2)")
        self.assertEqual(list(second.records)[0].values, ("007",))

    def test_dbf_retains_padding_deleted_flag_and_detects_truncation(self):
        path = self.root / "input.dbf"
        header = bytearray(32)
        header[0] = 3
        struct.pack_into("<IHH", header, 4, 2, 97, 8)
        descriptors = []
        for name, kind, width in [(b"name", ord("C"), 4), (b"num", ord("N"), 3)]:
            descriptor = bytearray(32)
            descriptor[:len(name)] = name
            descriptor[11], descriptor[16] = kind, width
            descriptors.append(descriptor)
        payload = bytes(header) + b"".join(descriptors) + b"\r" + b" abc  12" + b"*xyz   0" + b"\x1a"
        path.write_bytes(payload)
        table = dbf_table(path)
        records = list(table.records)
        self.assertEqual(records[0].values, ("abc ", " 12"))
        self.assertTrue(records[1].metadata["deleted"])
        self.assertEqual(len(list(dbf_table(path, include_deleted=False).records)), 1)
        self.assertEqual(table.metadata["fields"][1]["type"], "N")
        path.write_bytes(payload[:-4])
        with self.assertRaisesRegex(ValueError, "Truncated DBF record"):
            list(dbf_table(path).records)


if __name__ == "__main__":
    unittest.main()
