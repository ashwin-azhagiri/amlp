"""Loss-preserving, standard-library readers for the project's raw SQLite layer.

Readers return ``RawTable(name, columns, records, metadata)``. ``table.headers``
contains unique, case-insensitive SQL-safe column keys; each RawColumn retains
the exact source header as ``original_name``. Records carry a source row number,
a fixed-width tuple of unnormalized strings/None, and format-specific metadata.

CSV/XLSX values are logical cell text, not retyped numbers/dates. XLSX shared
strings are resolved, with their stored indices retained in cell metadata.
Numeric date serials are never converted. DBF values retain field padding, and
deleted records are included by default so the raw layer can preserve them.
"""

from __future__ import annotations

import codecs
import csv
import io
import posixpath
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


@dataclass(frozen=True)
class RawColumn:
    position: int
    name: str
    original_name: str | None


@dataclass(frozen=True)
class RawRecord:
    row_number: int
    values: tuple[str | None, ...]
    metadata: dict = field(default_factory=dict)


@dataclass
class RawTable:
    name: str
    columns: tuple[RawColumn, ...]
    records: Iterable[RawRecord]
    metadata: dict

    @property
    def headers(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns)


def columns_for(headers: Iterable[str | None]) -> tuple[RawColumn, ...]:
    """Keep source spelling where possible; retain collisions/blanks in metadata."""
    used = set()
    output = []
    for index, original in enumerate(headers, 1):
        candidate = original if original and "\0" not in original else f"column_{index}"
        base, suffix = candidate, 1
        while candidate.casefold() in used:
            suffix += 1
            candidate = f"{base}__{suffix}"
        used.add(candidate.casefold())
        output.append(RawColumn(index, candidate, original))
    return tuple(output)


@contextmanager
def _binary(path: str | Path, member: str | None = None):
    if member is None:
        with Path(path).open("rb") as stream:
            yield stream
    else:
        with zipfile.ZipFile(path) as archive, archive.open(member) as stream:
            yield stream


def _encoding(path: str | Path, member: str | None) -> str:
    """Validate the entire byte stream; a prefix alone can miss later Latin1."""
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    try:
        with _binary(path, member) as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                decoder.decode(chunk, final=False)
            decoder.decode(b"", final=True)
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "latin1"


def csv_table(path: str | Path, member: str | None = None, *, encoding: str | None = None) -> RawTable:
    """Read plain or ZIP-contained CSV; row_number is the logical file row (header=1).

    Short rows retain None padding; excess fields remain in metadata.extra_values.
    Latin1 fallback is reversible byte decoding, not a claim of charset certainty.
    """
    path = Path(path)
    encoding = encoding or _encoding(path, member)
    with _binary(path, member) as binary:
        reader = csv.reader(io.TextIOWrapper(binary, encoding=encoding, newline=""))
        header = next(reader, [])
    columns = columns_for(header)

    def records():
        with _binary(path, member) as binary:
            reader = csv.reader(io.TextIOWrapper(binary, encoding=encoding, newline=""))
            next(reader, None)
            for row_number, row in enumerate(reader, 2):
                metadata = {"line_end": reader.line_num, "original_field_count": len(row)}
                if len(row) > len(columns):
                    metadata["extra_values"] = row[len(columns):]
                yield RawRecord(row_number, tuple((row + [None] * len(columns))[:len(columns)]), metadata)

    return RawTable(member or path.name, columns, records(), {
        "format": "csv", "encoding": encoding, "source_header": header,
        "header_row_number": 1, "archive_member": member,
    })


def _rich_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    # Phonetic guides (rPh) are annotations, not part of displayed cell text.
    return "".join((child.text or "") if child.tag == S + "t" else
                   "".join(t.text or "" for t in child.findall(S + "t"))
                   for child in element if child.tag in {S + "t", S + "r"})


def _col_index(reference: str) -> int:
    match = re.match(r"^([A-Za-z]+)", reference)
    if not match:
        raise ValueError(f"Invalid XLSX cell reference: {reference!r}")
    value = 0
    for letter in match[1].upper():
        value = value * 26 + ord(letter) - ord("A") + 1
    return value - 1


def _cells(row: ET.Element, strings: list[str]):
    values, metadata = {}, {}
    for cell in row.findall(S + "c"):
        reference = cell.get("r")
        if not reference:
            raise ValueError("XLSX cell missing its reference")
        index = _col_index(reference)
        scalar = cell.find(S + "v")
        stored = scalar.text or "" if scalar is not None else ""
        kind = cell.get("t", "n")
        text = stored
        if kind == "s" and stored:
            try:
                text = strings[int(stored)]
            except (ValueError, IndexError) as error:
                raise ValueError(f"Invalid shared-string index at {reference}") from error
        elif kind == "inlineStr":
            text = _rich_text(cell.find(S + "is"))
        values[index] = text
        details = {"type": kind, "style": cell.get("s"), "stored_value": stored,
                   "has_value_element": scalar is not None}
        formula = cell.find(S + "f")
        if formula is not None:
            details["formula"] = formula.text or ""
            details["formula_attributes"] = dict(formula.attrib)
        metadata[reference] = details
    return values, metadata


def xlsx_tables(path: str | Path, member: str | None = None) -> Iterator[RawTable]:
    """Read every workbook sheet, preserving numeric scalars, styles and formulas.

    ZIP-contained XLSX is buffered once (27 MB for the supplied DAD workbook);
    sheet rows are streamed. The first physical row is the header. Missing cells
    are None; explicitly present blank cells are "". Worksheet dimension and cell
    metadata are retained, including the 1900/1904 date-system setting.
    """
    path = Path(path)
    with _binary(path, member) as stream:
        payload = stream.read()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        properties = workbook.find(S + "workbookPr")
        date1904 = properties is not None and properties.get("date1904", "0").lower() in {"1", "true"}
        relations = {r.attrib["Id"]: r.attrib["Target"] for r in
                     ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
                     if r.get("TargetMode") != "External"}
        styles = archive.read("xl/styles.xml").decode("utf-8") if "xl/styles.xml" in archive.namelist() else None
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            with archive.open("xl/sharedStrings.xml") as stream:
                root = None
                for event, element in ET.iterparse(stream, events=["start", "end"]):
                    if root is None:
                        root = element
                    if event == "end" and element.tag == S + "si":
                        strings.append(_rich_text(element))
                        root.clear()
        sheets = []
        for sheet in workbook.find(S + "sheets"):
            target = relations[sheet.attrib[R + "id"]]
            sheet_path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
            sheets.append((sheet.attrib["name"], sheet_path, dict(sheet.attrib)))

    for sheet_name, sheet_path, sheet_attributes in sheets:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive, archive.open(sheet_path) as stream:
            width, header_row, header_values, header_cells, dimension = 0, None, {}, {}, None
            for _, element in ET.iterparse(stream, events=["end"]):
                if element.tag == S + "dimension":
                    dimension = element.get("ref")
                    if dimension:
                        width = _col_index(dimension.split(":")[-1]) + 1
                if element.tag == S + "row":
                    header_row = int(element.get("r", "1"))
                    header_values, header_cells = _cells(element, strings)
                    width = max(width, max(header_values, default=-1) + 1)
                    break
        columns = columns_for(header_values.get(index) for index in range(width))

        def records(sheet_path=sheet_path, width=width, header_row=header_row):
            with zipfile.ZipFile(io.BytesIO(payload)) as archive, archive.open(sheet_path) as stream:
                data = None
                for event, element in ET.iterparse(stream, events=["start", "end"]):
                    if event == "start" and element.tag == S + "sheetData":
                        data = element
                    if event != "end" or element.tag != S + "row":
                        continue
                    row_number = int(element.get("r", "0"))
                    if row_number > (header_row or 0):
                        values, cell_metadata = _cells(element, strings)
                        extras = {str(index): value for index, value in values.items() if index >= width}
                        metadata = {"cells": cell_metadata, "row_attributes": dict(element.attrib)}
                        if extras:
                            metadata["extra_values_by_zero_based_column"] = extras
                        yield RawRecord(row_number, tuple(values.get(index) for index in range(width)), metadata)
                    if data is not None:
                        data.clear()

        yield RawTable(sheet_name, columns, records(), {
            "format": "xlsx", "archive_member": member, "worksheet_path": sheet_path,
            "sheet_attributes": sheet_attributes, "date1904": date1904,
            "styles_xml": styles, "dimension": dimension, "header_row_number": header_row,
            "header_cells": header_cells,
            "source_header": [header_values.get(index) for index in range(width)],
        })


def dbf_table(path: str | Path, member: str | None = None, *, include_deleted: bool = True,
              encoding: str = "latin1") -> RawTable:
    """Read DBF directly or inside ZIP; retain descriptors, field padding and tombstones."""
    path = Path(path)
    if member is None and path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            matches = [n for n in archive.namelist() if n.lower().endswith(".dbf")]
            if len(matches) != 1:
                raise ValueError("Specify member when an archive has zero/multiple DBF files")
            member = matches[0]
    with _binary(path, member) as stream:
        header = stream.read(32)
        if len(header) != 32:
            raise ValueError("Truncated DBF header")
        count, header_length, record_length = struct.unpack_from("<IHH", header, 4)
        descriptors = stream.read(header_length - 32)
    fields = []
    for offset in range(0, len(descriptors), 32):
        if descriptors[offset] == 13:
            break
        descriptor = descriptors[offset:offset + 32]
        if len(descriptor) != 32:
            raise ValueError("Truncated DBF field descriptor")
        fields.append({"name": descriptor[:11].split(b"\0")[0].decode(encoding),
                       "type": chr(descriptor[11]), "length": descriptor[16],
                       "decimal_places": descriptor[17], "descriptor_hex": descriptor.hex()})
    if 1 + sum(field["length"] for field in fields) != record_length:
        raise ValueError("Unsupported DBF record layout")
    columns = columns_for(field["name"] for field in fields)

    def records():
        with _binary(path, member) as stream:
            stream.read(header_length)
            for index in range(1, count + 1):
                raw = stream.read(record_length)
                if len(raw) != record_length:
                    raise ValueError(f"Truncated DBF record {index}")
                if raw[:1] not in {b" ", b"*"}:
                    raise ValueError(f"Invalid DBF deletion flag at record {index}")
                deleted = raw[:1] == b"*"
                if deleted and not include_deleted:
                    continue
                values, offset = [], 1
                for field in fields:
                    values.append(raw[offset:offset + field["length"]].decode(encoding))
                    offset += field["length"]
                yield RawRecord(index, tuple(values), {"deleted": deleted, "deletion_flag": raw[:1].decode("ascii")})

    return RawTable(member or path.name, columns, records(), {
        "format": "dbf", "encoding": encoding, "archive_member": member,
        "declared_record_count": count, "header_length": header_length,
        "record_length": record_length, "header_hex": header.hex(),
        "language_driver_id": header[29], "fields": fields,
        "include_deleted": include_deleted,
    })
