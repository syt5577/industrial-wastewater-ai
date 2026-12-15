"""第 11 课独立任务参考。"""

import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_11 import log_issues


def read_for_ingestion(path: Path, doc_id: str) -> tuple[str | None, list[dict]]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        code = "READ_FAILED"
    else:
        if text.strip():
            return text, []
        code = "EMPTY_SOURCE"
    return None, [{"code": code, "entity_id": doc_id, "severity": "error"}]


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "规程.txt"
        path.write_bytes(b"\xff")
        _, issues = read_for_ingestion(path, "DEMO-01")
    logging.basicConfig(format="%(levelname)s %(message)s")
    log_issues(issues, logging.getLogger(__name__))
    assert issues[0]["code"] == "READ_FAILED"
