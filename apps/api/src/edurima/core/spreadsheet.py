"""Helpers for CSV files that admins open in Excel or Google Sheets."""

# Excel reads a UTF-8 file as UTF-8 only when it starts with this mark
# (otherwise Arabic shows as mojibake).
UTF8_BOM = "\ufeff"


def safe_cell(value: str) -> str:
    """Stop spreadsheet apps from running a cell as a formula (=, +, -, @, tab, CR)."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value
