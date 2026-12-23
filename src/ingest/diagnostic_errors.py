"""Capture parser failures without leaking unrestricted exception messages."""

from contextlib import contextmanager
from contextvars import ContextVar
import re
import traceback

from .models import Issue


_traces = ContextVar("ingestion_debug_traces", default=None)


@contextmanager
def capture_traces(enabled):
    traces = []
    token = _traces.set(traces if enabled else None)
    try:
        yield traces
    finally:
        _traces.reset(token)


def exception_issue(code, exc, stage, location=None):
    name = type(exc).__name__
    message = "Details withheld in the default report."
    if isinstance(exc, KeyError) and len(exc.args) == 1 and isinstance(exc.args[0], str):
        key = exc.args[0]
        if re.fullmatch(r"rId[0-9]+", key):
            message = f"Missing relationship {key}."
        elif match := re.fullmatch(
            r"(?:There is no item named ')?(/?(?:word|xl|_rels)/(?:_rels/)?"
            r"(?:document|workbook|sharedStrings|styles|sheet[0-9]+)\.xml(?:\.rels)?|\[Content_Types\]\.xml)"
            r"(?:' in the archive)?", key
        ):
            message = f"Missing package member {match[1]}."
        else:
            message = "Required package or configuration key missing. See local debug trace for the key."
    elif isinstance(exc, UnicodeDecodeError):
        message = f"Cannot decode bytes {exc.start}–{exc.end} using the configured encoding."
    elif isinstance(exc, OSError) and exc.errno is not None:
        message = f"File operation failed (errno {exc.errno})."
    details = {**(location or {}), "processing_stage": stage, "exception_type": name, "exception_message": message}
    traces = _traces.get()
    if traces is not None:
        traces.append({"error_code": code, "processing_stage": stage, "traceback": traceback.format_exc()})
    return Issue(code, f"{name}: {message}", location=details)
