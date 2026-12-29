"""
feedback_store.py — one place that writes rows to contribution_log.csv.

Used by both the Feedback page and the translator's inline "Feedback" correction,
so all entries land in the same CSV with the same mechanism.

Rules that keep existing data safe:
* Existing columns, their order and every stored row are never changed or removed.
* A row is appended under the file's existing header; columns the row doesn't
  have are left empty.
* If a row brings NEW columns (e.g. corrected_translation), they are added at
  the END of the header once, and older rows get empty values for them.
* A lock prevents two users from writing at the same moment.
"""
import os
import csv
import threading
from pathlib import Path

_LOCK = threading.Lock()


def feedback_log_path() -> Path:
    # Same location the Feedback page has always used.
    return Path(os.environ.get("FEEDBACK_LOG", "contribution_log.csv"))


EXCLUDED_COLUMNS = {"email", "office", "rating", "email_sent"}


def append_row(row: dict, path=None) -> None:
    path = Path(path) if path else feedback_log_path()
    # Permanently exclude specified columns from being stored or added
    row = {k: v for k, v in row.items() if k.lower() not in EXCLUDED_COLUMNS}
    with _LOCK:
        # New file: header = this row's columns
        if not path.exists() or path.stat().st_size == 0:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(row.keys()))
                writer.writeheader()
                writer.writerow(row)
            return

        with open(path, "r", newline="", encoding="utf-8") as f:
            header = next(csv.reader(f), [])

        new_cols = [k for k in row if k not in header]

        # Normal case: append under the existing header (missing values -> "")
        if not new_cols:
            with open(path, "a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=header, restval="").writerow(row)
            return

        # Row brings new columns: add them at the end, keep all old rows as-is
        with open(path, "r", newline="", encoding="utf-8") as f:
            old_rows = list(csv.DictReader(f))
        merged = header + new_cols
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=merged, restval="")
            writer.writeheader()
            writer.writerows(old_rows)
            writer.writerow(row)
        tmp.replace(path)
