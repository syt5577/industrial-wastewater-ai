"""Spreadsheet tables with cell addresses, original types, and formula status."""

from contextlib import ExitStack
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import BadZipFile

from ..diagnostic_errors import exception_issue
from ..models import Issue, ParsedBlock, ParsedDocument
from .table_headers import likely_single_header


SIMPLE_FORMAT = re.compile(r'^[#0]+(?:\.([0#]+))?(?:(%)|\s*"([^"]+)")?$')


def _source(sheet: str, coordinates: str, **fields) -> dict:
    return {"kind": "xlsx", "sheet": sheet, "range": coordinates, **fields}


def _json_value(value):
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return value


def _cell_text(value, number_format: str) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)) and (spec := SIMPLE_FORMAT.fullmatch(number_format)):
        decimals, percent, units = spec.groups()
        amount = Decimal(str(value))
        places = len(decimals or "")
        with localcontext() as context:
            context.rounding = ROUND_HALF_UP
            if percent:
                amount *= 100
            display = format(amount, f".{places}f")
        if decimals and "#" in decimals:
            integer, fraction = display.split(".")
            fraction = fraction.rstrip("0").ljust(decimals.count("0"), "0")
            display = integer + ("." + fraction if fraction else "")
        if percent:
            return display + "%"
        if units:
            return display + " " + units.strip()
        return display
    if isinstance(value, timedelta):
        return str(value)
    return str(_json_value(value))


def parse_xlsx(path: Path, options: dict) -> ParsedDocument:
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    from openpyxl.worksheet.cell_range import CellRange
    from openpyxl.xml import LXML

    xml_errors = (ElementTree.ParseError,)
    if LXML:
        from lxml.etree import XMLSyntaxError
        xml_errors += (XMLSyntaxError,)

    stage = "open_package"
    try:
        with ExitStack() as stack:
            source_file = stack.enter_context(path.open("rb"))
            workbook = load_workbook(source_file, data_only=False, keep_links=False)
            stack.callback(workbook.close)
            cache_file = stack.enter_context(path.open("rb"))

            def read_cache():
                cached = load_workbook(cache_file, data_only=True, keep_links=False)
                stack.callback(cached.close)
                return cached

            stage = "parse_workbook_structure"
            return _parse_workbook(workbook, options, CellRange, read_cache)
    except (OSError, KeyError, TypeError, ValueError, BadZipFile, InvalidFileException, *xml_errors) as exc:
        return ParsedDocument([], [exception_issue("xlsx_read_failed", exc, stage)])


def _parse_workbook(workbook, options: dict, cell_range, read_cache) -> ParsedDocument:
    maximum_cells = options.get("max_cells_per_sheet", 250_000)
    if type(maximum_cells) is not int or maximum_cells < 1:
        raise ValueError("max_cells_per_sheet must be a positive integer")
    configured_regions = options.get("regions", [])
    if not isinstance(configured_regions, list):
        raise ValueError("regions must be a list of ranges")
    issues = []
    blocks = []
    cached_workbook = None
    for rule in configured_regions:
        if rule.get("sheet") not in workbook.sheetnames:
            issues.append(Issue("xlsx_unknown_sheet", "A configured worksheet was not found."))

    for sheet in workbook.worksheets:
        explicit = [rule for rule in configured_regions if rule.get("sheet") == sheet.title]
        if configured_regions and not explicit:
            continue
        if sheet.sheet_state != "visible" and not options.get("include_hidden"):
            severity = "error" if explicit else "warning"
            issues.append(Issue("xlsx_hidden_sheet", "Hidden worksheet was excluded.", severity,
                                _source(sheet.title, sheet.calculate_dimension())))
            continue
        regions = _get_regions(sheet, explicit, cell_range, maximum_cells, issues)
        used_ranges = []
        for region, rule, auto in regions:
            if any(not region.isdisjoint(previous) for previous in used_ranges):
                issues.append(Issue("xlsx_overlapping_regions", "Configured ranges overlap.",
                                    location=_source(sheet.title, region.coord)))
                continue
            used_ranges.append(region)
            if (region.size["rows"] * region.size["columns"] > maximum_cells
                    or region.max_col > 16_384 or region.max_row > 1_048_576):
                issues.append(Issue("xlsx_region_too_large", "Range exceeds ingestion limits.",
                                    location=_source(sheet.title, region.coord)))
                continue
            header_count = rule.get("header_rows", options.get("header_rows"))
            if "header_rows" not in rule and "header_rows" not in options:
                first = next(sheet.iter_rows(min_row=region.min_row, max_row=region.min_row,
                                             min_col=region.min_col, max_col=region.max_col, values_only=True))
                header_count = int(likely_single_header(first, has_body=region.size["rows"] > 1))
                if not header_count:
                    issues.append(Issue("xlsx_table_header_unconfirmed",
                                        "Workbook header not confirmed; all rows retained as data.",
                                        "warning", _source(sheet.title, region.coord)))
            if type(header_count) is not int or not 0 <= header_count < region.size["rows"]:
                issues.append(Issue("xlsx_header_rows", "header_rows leaves no valid data rows.",
                                    location=_source(sheet.title, region.coord)))
                continue
            has_formulas = any(
                cell.data_type == "f"
                for row in sheet.iter_rows(min_row=region.min_row, max_row=region.max_row,
                                           min_col=region.min_col, max_col=region.max_col)
                for cell in row
            )
            if has_formulas and cached_workbook is None:
                cached_workbook = read_cache()
            cache_sheet = cached_workbook[sheet.title] if has_formulas else None
            if has_formulas:
                severity = "warning" if options.get("accept_formula_cache") else "error"
                message = "Verify formula caches against the source workbook before approving this range."
                issues.append(Issue("xlsx_formula_cache_unverified", message, severity,
                                    _source(sheet.title, region.coord)))
            block = _read_region(sheet, cache_sheet, region, rule, header_count, options, auto, issues)
            if block is not None:
                blocks.append(block)
    return ParsedDocument(blocks, issues)


def _get_regions(sheet, explicit, cell_range, maximum_cells, issues):
    if explicit:
        return [(cell_range(rule["range"]), rule, False) for rule in explicit]

    dimensions = cell_range(sheet.calculate_dimension())
    if dimensions.size["rows"] * dimensions.size["columns"] > maximum_cells:
        issues.append(Issue("xlsx_sheet_too_large", "Worksheet requires configured ranges.",
                            location=_source(sheet.title, dimensions.coord)))
        return []
    populated = [
        cell for row in sheet.iter_rows(min_row=dimensions.min_row, max_row=dimensions.max_row,
                                        min_col=dimensions.min_col, max_col=dimensions.max_col)
        for cell in row if cell.value is not None
    ]
    if not populated:
        return []
    if sheet.tables:
        named = [(cell_range(table.ref), {"title": table.displayName, "header_rows": table.headerRowCount}, False)
                 for table in sheet.tables.values()]
        if any(not any(cell.coordinate in bounds for bounds, _, _ in named) for cell in populated):
            issues.append(Issue("xlsx_unmapped_content", "Cells outside Excel tables require explicit ranges.",
                                location=_source(sheet.title, dimensions.coord)))
        return named

    region = cell_range(min_row=min(cell.row for cell in populated), max_row=max(cell.row for cell in populated),
                        min_col=min(cell.column for cell in populated), max_col=max(cell.column for cell in populated))
    return [(region, {}, True)]


def _hidden_column(sheet, column: int) -> bool:
    from openpyxl.utils import column_index_from_string

    for dimension in sheet.column_dimensions.values():
        if not dimension.hidden:
            continue
        start = dimension.min or column_index_from_string(dimension.index)
        if start <= column <= (dimension.max or start):
            return True
    return False


def _merged_cells(sheet, region, header_count, issues) -> tuple[dict, list[int]]:
    locations = {}
    no_split = set()
    for merged in sheet.merged_cells.ranges:
        if merged.isdisjoint(region):
            continue
        if not merged.issubset(region):
            issues.append(Issue("xlsx_partial_merge", "Configured range cuts through a merged cell.",
                                location=_source(sheet.title, merged.coord)))
            continue
        first_body_row = region.min_row + header_count
        if merged.min_row < first_body_row <= merged.max_row:
            issues.append(Issue("xlsx_merge_across_header", "Merged cell crosses the header/data boundary.",
                                location=_source(sheet.title, merged.coord)))
        if merged.min_row >= first_body_row:
            no_split.update(row - first_body_row for row in range(merged.min_row + 1, merged.max_row + 1))
        original = sheet.cell(merged.min_row, merged.min_col)
        for row, column in merged.cells:
            if (row, column) != (merged.min_row, merged.min_col):
                locations[row, column] = original
    return locations, sorted(no_split)


def _cell_data(sheet, cell, original, cache_sheet, issues) -> dict:
    location = _source(sheet.title, cell.coordinate, cell=cell.coordinate, row=cell.row, col=cell.column)
    entry = {"source": location, "number_format": original.number_format, "data_type": original.data_type}
    if cell is not original:
        entry["merged_from"] = _source(sheet.title, original.coordinate, cell=original.coordinate,
                                      row=original.row, col=original.column)
    value = original.value
    data_type = original.data_type
    if data_type == "f":
        formula = value if isinstance(value, str) else {
            "type": type(value).__name__,
            "text": getattr(value, "text", None),
            "ref": getattr(value, "ref", None),
        }
        cached_cell = cache_sheet[original.coordinate]
        value = cached_cell.value
        data_type = cached_cell.data_type
        entry["formula"] = formula
        entry["cached_value"] = _json_value(value)
        if value is None and cell is original:
            issues.append(Issue("xlsx_formula_cache_missing", "Formula has no cached result.", location=location))
    if data_type == "e" and cell is original:
        issues.append(Issue("xlsx_error_cell", "Cell contains an Excel error.", location=location))
    entry["value"] = _json_value(value)
    entry["text"] = _cell_text(value, original.number_format)
    return entry


def _read_region(sheet, cache_sheet, region, rule, header_count, options, auto, issues):
    source = _source(sheet.title, region.coord, row_start=region.min_row, row_end=region.max_row)
    merged_locations, no_split = _merged_cells(sheet, region, header_count, issues)
    hidden_rows = {index for index, dimension in sheet.row_dimensions.items() if dimension.hidden}
    hidden_columns = {column for column in range(region.min_col, region.max_col + 1) if _hidden_column(sheet, column)}
    rows = []
    for cells in sheet.iter_rows(min_row=region.min_row, max_row=region.max_row,
                                 min_col=region.min_col, max_col=region.max_col):
        row = []
        for cell in cells:
            original = merged_locations.get((cell.row, cell.column), cell)
            if not options.get("include_hidden") and original.value is not None:
                if cell.row in hidden_rows or cell.column in hidden_columns:
                    issues.append(Issue("xlsx_hidden_data", "Range includes hidden cell data.", location=source))
                    return None
            row.append(_cell_data(sheet, cell, original, cache_sheet, issues))
        rows.append(row)

    headers, body = rows[:header_count], rows[header_count:]
    if not any(cell["text"].strip() for row in body for cell in row):
        issues.append(Issue("xlsx_empty_region", "Range contains no readable data rows.", location=source))
        return None
    if auto:
        _validate_automatic_region(headers, body, source, issues)
    notes = rule.get("notes", [])
    if not isinstance(notes, list):
        raise ValueError("Workbook notes must be a list")
    table = {
        "title": rule.get("title") or sheet.title,
        "header_rows": headers,
        "rows": body,
        "notes": notes,
        "source": source,
        "no_split_before_rows": no_split,
    }
    text = "\n".join(" | ".join(cell["text"] for cell in row) for row in rows)
    return ParsedBlock("table", text, (sheet.title,), (source,), table, True)


def _validate_automatic_region(headers, body, source, issues):
    if any(not any(cell["text"].strip() for cell in row) for row in body):
        issues.append(Issue("xlsx_disjoint_rows", "Blank rows inside a detected table require configured ranges.",
                            location=source))
    if not headers:
        return
    labels = [tuple(cell["text"].strip() for cell in column) for column in zip(*headers)]
    populated_columns = [any(cell["text"].strip() for cell in column) for column in zip(*body)]
    active_labels = [label for label, populated in zip(labels, populated_columns) if populated]
    if any(not any(label) for label in active_labels) or len(set(active_labels)) != len(active_labels):
        issues.append(Issue("xlsx_ambiguous_headers", "Missing or repeated headers require configured ranges.",
                            location=source))
