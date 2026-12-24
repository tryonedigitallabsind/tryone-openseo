"""CSV and JSON exports."""

import csv
import io
import json

ISSUE_FIELDS = ["severity", "category", "kind", "title", "url", "explanation", "why", "fix", "detected_at", "resolved", "note"]


def safe_cell(value) -> str:
    """Stop spreadsheet programs from running text from a crawled site as a formula."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def to_csv(rows: list[dict], fields: list[str]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(fields)
    for row in rows:
        writer.writerow([safe_cell(row.get(f)) for f in fields])
    return out.getvalue().encode("utf-8-sig")


def to_json(data) -> bytes:
    return json.dumps(data, indent=2, ensure_ascii=False, default=str).encode("utf-8")
