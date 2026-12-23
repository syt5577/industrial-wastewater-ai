"""File-backed run state and atomic publication of immutable corpora."""

from contextlib import contextmanager
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time


SCHEMA_VERSION = 1
DATA_FILES = ("documents.jsonl", "parent_chunks.jsonl", "child_chunks.jsonl")
DIGEST_RE = re.compile(r"[0-9a-f]{64}")


def _json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"unsupported JSON value: {type(value).__name__}")


def canonical_json(value) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False,
        separators=(",", ":"), default=_json_default,
    ).encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@contextmanager
def writer_lock(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".ingestion.lock"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise RuntimeError(f"another run owns the lock: {lock}") from exc
    try:
        yield
    finally:
        lock.rmdir()


def _replace(path: Path, payload: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp = Path(filename)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        _install(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _install(source: Path, target: Path):
    for attempt in range(5):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05 * (attempt + 1))


def write_json(path: Path, record):
    _replace(path, canonical_json(record) + b"\n")


def read_json(path: Path):
    with path.open("rb") as stream:
        return json.load(stream)


def read_pointer(root: Path, *, experimental=False) -> str | None:
    pointer = "CURRENT_PARTIAL" if experimental else "CURRENT"
    try:
        value = (root / pointer).read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return None
    if not DIGEST_RE.fullmatch(value):
        raise ValueError(f"invalid {pointer} snapshot identifier")
    return value


def verified_snapshot(root: Path, snapshot_id: str, *, experimental=False) -> dict:
    if not DIGEST_RE.fullmatch(snapshot_id):
        raise ValueError("invalid snapshot identifier")
    directory = root / "snapshots" / snapshot_id
    manifest = read_json(directory / "manifest.json")
    if manifest.get("schema_version") != SCHEMA_VERSION or manifest.get("snapshot_id") != snapshot_id:
        raise ValueError("snapshot manifest does not match the pointer")
    if set(manifest.get("files", {})) != set(DATA_FILES):
        raise ValueError("snapshot file list does not match the schema")
    publication = manifest.get("publication")
    if experimental != (publication is not None) or _snapshot_id(manifest["files"], publication) != snapshot_id:
        raise ValueError("snapshot channel or content identity failed verification")
    if experimental and manifest.get("publication_status") != publication["publication_status"]:
        raise ValueError("experimental snapshot publication status failed verification")
    for name in DATA_FILES:
        payload = (directory / name).read_bytes()
        description = manifest["files"][name]
        if digest(payload) != description["sha256"] or payload.count(b"\n") != description["records"]:
            raise ValueError(f"snapshot file failed verification: {name}")
    return manifest


def active_documents(root: Path, snapshot_id: str | None) -> list[dict]:
    if snapshot_id is None:
        return []
    verified_snapshot(root, snapshot_id)
    file = root / "snapshots" / snapshot_id / "documents.jsonl"
    with file.open("rb") as stream:
        return [json.loads(line)["metadata"] for line in stream]


def block_serving(root: Path, doc_ids: set[str]):
    write_json(root / "SERVING_BLOCKED", sorted(doc_ids))


def unblock_serving(root: Path):
    (root / "SERVING_BLOCKED").unlink(missing_ok=True)


def archive_original(source: Path, target: Path, expected_hash: str):
    def matches(path: Path) -> bool:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == expected_hash

    if target.exists():
        if not matches(target):
            raise ValueError("archived source does not match its expected SHA-256")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".source-", dir=target.parent) as directory:
        staged = Path(directory) / target.name
        with source.open("rb") as original, staged.open("wb") as backup:
            shutil.copyfileobj(original, backup, length=1_048_576)
            backup.flush()
            os.fsync(backup.fileno())
        if not matches(staged):
            raise ValueError("source changed during archiving")
        _install(staged, target)


def _snapshot_id(files: dict, publication: dict | None) -> str:
    identity = {"schema_version": SCHEMA_VERSION, "files": files}
    if publication is not None:
        identity["publication"] = publication
    return digest(canonical_json(identity))


def publish_snapshot(root: Path, documents: list[dict], parents: list[dict], children: list[dict],
                     *, publication: dict | None = None) -> str:
    grouped = dict(zip(DATA_FILES, (documents, parents, children), strict=True))
    snapshots = root / "snapshots"
    snapshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".staged-", dir=snapshots) as staging_name:
        staged = Path(staging_name) / "snapshot"
        staged.mkdir()
        files = {}
        for name, records in grouped.items():
            checksum = hashlib.sha256()
            with (staged / name).open("wb") as stream:
                for record in records:
                    line = canonical_json(record) + b"\n"
                    stream.write(line)
                    checksum.update(line)
                stream.flush()
                os.fsync(stream.fileno())
            files[name] = {"sha256": checksum.hexdigest(), "records": len(records)}

        snapshot_id = _snapshot_id(files, publication)
        manifest = {"schema_version": SCHEMA_VERSION, "snapshot_id": snapshot_id, "files": files}
        if publication is not None:
            manifest["publication"] = publication
            manifest["publication_status"] = publication["publication_status"]
        write_json(staged / "manifest.json", manifest)
        experimental = publication is not None
        final = snapshots / snapshot_id
        if final.exists():
            verified_snapshot(root, snapshot_id, experimental=experimental)
        else:
            staged.rename(final)
        if read_pointer(root, experimental=experimental) != snapshot_id:
            pointer = "CURRENT_PARTIAL" if experimental else "CURRENT"
            _replace(root / pointer, f"{snapshot_id}\n".encode("ascii"))
    return snapshot_id


def read_cached(root: Path, key: str, *, required=("document", "parents", "children", "issues")) -> dict | None:
    file = root / "cache" / f"{key}.json"
    try:
        item = read_json(file)
        payload = item["payload"]
        if item["sha256"] == digest(canonical_json(payload)) and all(
            field in payload for field in required
        ):
            return payload
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return None


def write_cached(root: Path, key: str, payload: dict):
    write_json(root / "cache" / f"{key}.json", {"sha256": digest(canonical_json(payload)), "payload": payload})
