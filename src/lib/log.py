"""Structured server logs: one JSON object per line, with IDs only."""

import json
import sys
from pathlib import Path

from sqlalchemy.exc import DBAPIError


def log_error(event: str, error: BaseException | None = None, **ids: object) -> None:
    """Logs a failure by its type and place. Messages stay out, since they can hold keys, addresses, or content."""
    record: dict[str, object] = {"event": event, **ids}
    if error is not None:
        record["error"] = type(error).__name__
        if isinstance(error, DBAPIError):
            # The driver's text, such as `UNIQUE constraint failed: users.email`, without the statement's values.
            record["reason"] = str(error.orig)
        trace = error.__traceback__
        while trace is not None and trace.tb_next is not None:
            trace = trace.tb_next
        if trace is not None:
            file = Path(trace.tb_frame.f_code.co_filename).name
            record["at"] = f"{file}:{trace.tb_lineno}"
    print(json.dumps(record, default=str), file=sys.stderr)
