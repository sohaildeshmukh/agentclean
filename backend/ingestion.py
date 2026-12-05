"""Bounded tabular ingestion that does not infer types from CSV strings."""
import csv
import io
import zipfile
import pandas as pd
from openpyxl import load_workbook

class IngestionError(ValueError):
    pass

def ingest(raw: bytes, extension: str, max_rows: int, max_columns: int):
    warnings = []
    if extension == "csv":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise IngestionError("CSV must use UTF-8 encoding. Save as CSV UTF-8 and upload again.") from exc
        try:
            reader = csv.reader(io.StringIO(text, newline=""), strict=True)
            header = next(reader, None)
            if not header:
                raise IngestionError("The file needs a non-empty header row.")
            if len(header) > max_columns:
                raise IngestionError("Dataset exceeds the column limit.")
            rows = []
            for row in reader:
                if not row:
                    continue
                if len(row) != len(header):
                    raise IngestionError(f"CSV record {len(rows)+2} has a different number of fields than the header.")
                if len(rows) >= max_rows:
                    raise IngestionError("Dataset exceeds the row limit.")
                rows.append([None if value == "" else value for value in row])
        except csv.Error as exc:
            raise IngestionError("Malformed CSV or a field exceeds the parser limit. Check quoting and field sizes.") from exc
        frame = pd.DataFrame(rows, columns=header, dtype=object)
        metadata = {"format": "csv", "encoding": "utf-8-sig", "delimiter": ",",
                    "value_policy": "Non-empty fields preserved as text; empty fields are missing.",
                    "warnings": warnings}
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 100 * 1024 * 1024:
                    raise IngestionError("Expanded workbook exceeds the 100 MB safety limit.")
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
            try:
                sheet = workbook.worksheets[0]
                if sheet.max_column > max_columns or sheet.max_row > max_rows + 1:
                    raise IngestionError("Worksheet dimensions exceed dataset limits; remove unused formatted rows or columns.")
                values = sheet.iter_rows(values_only=True)
                header = next(values, None)
                if not header:
                    raise IngestionError("The worksheet needs a header row.")
                header = ["" if value is None else str(value) for value in header]
                rows = []
                formulas = 0
                for row in values:
                    if len(rows) >= max_rows or len(row) > max_columns:
                        raise IngestionError("Dataset exceeds worksheet limits.")
                    formulas += sum(isinstance(value, str) and value.startswith("=") for value in row)
                    rows.append(list(row))
                frame = pd.DataFrame(rows, columns=header, dtype=object)
                if len(workbook.worksheets) > 1:
                    warnings.append("Only the first worksheet was imported.")
                if formulas:
                    warnings.append(f"{formulas} formula cells retained as formula text; formulas are not evaluated.")
                warnings.append("Excel number-format display styling is not applied to values. Exact workbook bytes are preserved.")
                metadata = {"format": "xlsx", "worksheet": sheet.title,
                            "value_policy": "Stored cell values retained; formulas kept as text.",
                            "warnings": warnings}
            finally:
                workbook.close()
        except IngestionError:
            raise
        except Exception as exc:
            raise IngestionError("Could not read the workbook. Upload a valid, unencrypted XLSX file.") from exc
    if not len(frame.columns):
        raise IngestionError("The file has no columns.")
    return frame, metadata

