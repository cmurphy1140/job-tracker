"""Human review step: nothing leaves the program until a person approves it.

Decisions are appended to a JSON log so every run can be audited afterwards.
"""


import json
import tempfile
from pathlib import Path


def review(items, decide, log_path):
    """Ask `decide(item) -> bool` about each item; return only the approved ones.

    Every decision (approved or rejected) is appended to the JSON list at
    `log_path` as {"item": str(item), "approved": bool}. The log file is created
    if missing and never truncated. Raises ValueError if an existing log file
    cannot be parsed as a JSON list so audit history is never silently wiped.
    """
    if not items:
        return []

    log_file = Path(log_path)
    entries = []
    if log_file.exists():
        content = log_file.read_text(encoding="utf-8").strip()
        if content:
            try:
                loaded = json.loads(content)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Review log {log_file} contains corrupt JSON "
                    f"({exc.msg} at line {exc.lineno}, column {exc.colno}). "
                    f"Fix or move the file before retrying so history is not lost."
                ) from exc
            if not isinstance(loaded, list):
                raise ValueError(
                    f"Review log {log_file} must contain a JSON list, got "
                    f"{type(loaded).__name__}. Fix or move the file before retrying."
                )
            entries = loaded

    kept = []
    for item in items:
        approved = bool(decide(item))
        item_val = item if isinstance(item, str) else str(item)
        entries.append({"item": item_val, "approved": approved})
        if approved:
            kept.append(item)

    log_file.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=str(log_file.parent), delete=False
        ) as tf:
            temp_name = tf.name
            json.dump(entries, tf, indent=2)
        Path(temp_name).replace(log_file)
    except Exception:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)
        raise
    return kept
