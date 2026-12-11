"""Read-only source discovery and WorkBuddy inventory reconciliation."""

from collections import defaultdict
from datetime import date, datetime, time
import hashlib
import math
import os
from pathlib import Path
import re
import stat
import unicodedata

from .models import Issue, SourceFile


_APPROVALS = {"approved", "pending", "excluded", "withdrawn"}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}")
_REQUIRED_COLUMNS = {"file_id", "original_name", "relative_path", "sha256"}
_INVENTORY_METADATA = (
    "business_category",
    "category_reason",
    "dup_flag",
    "same_name_variant",
    "rag_suitable",
    "is_structured",
    "is_template",
    "ocr_needed",
    "history_version",
    "need_manual_check",
    "sensitivity_level",
    "sensitivity_type",
)
_DOCUMENT_TYPES = {
    "业务流程及SOP": "sop",
    "污水接收标准及管理制度": "policy",
    "污水接收合同": "contract",
    "补充协议及商务备忘录": "contract",
    "合同模板": "template",
    "水质检测报告": "water_quality_report",
    "项目分析报告": "report",
    "历史价格及收费记录": "pricing_record",
    "污水处理报价": "pricing_record",
    "水量记录及结算资料": "settlement_record",
}
_OVERRIDE_KEYS = {"doc_id", "approval_status", "metadata", "parser_options", "legacy_chunks"}
_MANAGED_METADATA = {
    "doc_id", "file_id", "file_hash", "source_file", "source_relpath", "approval_status",
    "inventory_file_id", "inventory_snapshot_id", "inventory_source_relpath",
}


def hash_file(path: Path) -> str:
    """Compute a byte-level SHA-256 using bounded memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _relative_path(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("relative path must be a string")
    path = unicodedata.normalize("NFC", value.replace("\\", "/"))
    if any(part in {"", ".", ".."} or ":" in part or "\x00" in part for part in path.split("/")):
        raise ValueError(f"invalid relative path {value!r}")
    return path


def _path_key(path: str) -> str:
    return unicodedata.normalize("NFC", path.casefold())


def _json_value(value):
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return {key: _json_value(item) for key, item in value.items()}
    raise ValueError("expected a JSON-compatible value")


def _mapping(value, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a table")
    return _json_value(value)


def _validate_id(value: str, field: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{field} must be a stable identifier using ASCII letters, digits, dots, underscores or hyphens")
    return value


def _legacy_mappings(value) -> dict:
    mappings = _mapping(value, "legacy_chunks")
    normalized = {}
    ids = set()
    for anchor, entry in mappings.items():
        if not _SHA256.fullmatch(anchor) or not isinstance(entry, dict) or set(entry) != {"chunk_id", "content_sha256"}:
            raise ValueError("legacy_chunks entries require a SHA-256 source anchor, chunk_id and content_sha256")
        chunk_id = _validate_id(entry["chunk_id"], "legacy chunk_id")
        digest = entry["content_sha256"]
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise ValueError("legacy chunk content_sha256 must be a hexadecimal SHA-256")
        if chunk_id.casefold() in ids:
            raise ValueError("legacy chunk_id is assigned to multiple anchors")
        if anchor.lower() in normalized:
            raise ValueError("legacy source anchor is assigned to multiple chunks")
        ids.add(chunk_id.casefold())
        normalized[anchor.lower()] = {"chunk_id": chunk_id, "content_sha256": digest.lower()}
    return normalized


def _document_overrides(overrides: dict) -> dict:
    if not isinstance(overrides, dict):
        raise ValueError("documents must be a table keyed by source-relative path")
    policies = {}
    for path, data in overrides.items():
        normalized = _relative_path(path)
        key = _path_key(normalized)
        if key in policies:
            raise ValueError(f"colliding document override paths at {normalized!r}")
        if not isinstance(data, dict) or data.keys() - _OVERRIDE_KEYS:
            raise ValueError(f"invalid document override for {normalized!r}")
        policy = data.copy()
        if "doc_id" in policy:
            _validate_id(policy["doc_id"], "doc_id")
        if "approval_status" in policy and (
            not isinstance(policy["approval_status"], str) or policy["approval_status"] not in _APPROVALS
        ):
            raise ValueError(f"invalid approval_status for {normalized!r}")
        if "metadata" in policy:
            policy["metadata"] = _mapping(policy["metadata"], "metadata")
            if policy["metadata"].keys() & _MANAGED_METADATA:
                raise ValueError(f"metadata override for {normalized!r} sets a managed source field")
        if "parser_options" in policy:
            policy["parser_options"] = _mapping(policy["parser_options"], "parser_options")
        if "legacy_chunks" in policy:
            policy["legacy_chunks"] = _legacy_mappings(policy["legacy_chunks"])
        policies[key] = policy
    return policies


def _inventory_rows(inventory_path: Path | None) -> dict:
    if inventory_path is None:
        return {}

    from openpyxl import load_workbook

    snapshot_id = hash_file(inventory_path)
    workbook = load_workbook(inventory_path, read_only=True, data_only=True)
    try:
        if "File_Inventory" not in workbook.sheetnames:
            raise ValueError("missing File_Inventory worksheet")
        sheet = workbook["File_Inventory"]
        sheet.reset_dimensions()
        rows = sheet.values
        header = next(rows, ())
        columns = [name.strip() if isinstance(name, str) else name for name in header]
        named_columns = [name for name in columns if name not in (None, "")]
        if len(set(named_columns)) != len(named_columns) or not _REQUIRED_COLUMNS.issubset(columns):
            raise ValueError("File_Inventory requires unique file_id, original_name, relative_path and sha256 headers")
        inventory = {}
        ids = set()
        for row_number, values in enumerate(rows, start=2):
            if all(value is None or value == "" for value in values):
                continue
            row = dict(zip(columns, values))
            path = _relative_path(row.get("relative_path"))
            key = _path_key(path)
            file_id = _validate_id(row.get("file_id"), "inventory file_id")
            original_name = row.get("original_name")
            if not isinstance(original_name, str) or _path_key(original_name) != _path_key(path.rsplit("/", 1)[-1]):
                raise ValueError(f"File_Inventory row {row_number} original_name differs from relative_path")
            if key in inventory or file_id.casefold() in ids:
                raise ValueError(f"File_Inventory row {row_number} repeats a file_id or relative path")
            ids.add(file_id.casefold())
            digest = row.get("sha256")
            inventory[key] = {
                "path": path,
                "digest": digest.lower() if isinstance(digest, str) and _SHA256.fullmatch(digest) else None,
                "metadata": {
                    "inventory_file_id": file_id,
                    "inventory_snapshot_id": snapshot_id,
                    "inventory_source_relpath": path,
                    **{name: _json_value(row[name]) for name in _INVENTORY_METADATA if row.get(name) not in (None, "")},
                },
            }
    finally:
        workbook.close()
    if hash_file(inventory_path) != snapshot_id:
        raise ValueError("File_Inventory changed during discovery")
    return inventory


def _prior_sources(prior_records: list[dict]) -> tuple[dict, dict, dict]:
    if not isinstance(prior_records, list):
        raise ValueError("previous source records must be a list")
    by_path = defaultdict(list)
    by_hash = defaultdict(list)
    doc_ids = {}
    for record in prior_records:
        if not isinstance(record, dict):
            raise ValueError("previous source records must be tables")
        path = _relative_path(record.get("source_relpath"))
        doc_id = _validate_id(record.get("doc_id"), "previous doc_id")
        digest = record.get("file_hash")
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise ValueError(f"previous source record for {path!r} lacks a valid file_hash")
        key = _path_key(path)
        if by_path[key] and by_path[key][-1]["doc_id"] != doc_id:
            raise ValueError(f"previous source path {path!r} refers to multiple doc_ids")
        other_id = doc_ids.setdefault(doc_id.casefold(), doc_id)
        if other_id != doc_id:
            raise ValueError(f"previous doc_ids {doc_id!r} and {other_id!r} collide")
        entry = {
            "doc_id": doc_id,
            "path_key": key,
            "file_hash": digest.lower(),
            "metadata": _mapping(record.get("metadata", {}), "previous metadata"),
            "parser_options": _mapping(record.get("parser_options", {}), "previous parser_options"),
            "legacy_chunks": _legacy_mappings(record.get("legacy_chunks", {})),
        }
        by_path[key].append(entry)
        by_hash[digest.lower()].append(entry)
    return by_path, by_hash, doc_ids


def _entry_is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _scan(raw_dir: Path, inventory_path: Path | None) -> tuple[dict[str, Path], list[Issue]]:
    files = {}
    issues = []

    def walk_error(exc):
        issues.append(Issue("SOURCE_SCAN_FAILED", type(exc).__name__))

    for directory, subdirectories, names in os.walk(raw_dir, topdown=True, onerror=walk_error, followlinks=False):
        entries = defaultdict(list)
        for name in sorted([*subdirectories, *names]):
            if name.startswith((".", "~$")):
                continue
            path = Path(directory, name)
            if path == inventory_path:
                continue
            try:
                if "\\" in name:
                    raise ValueError("filename contains a literal backslash")
                relative = _relative_path(path.relative_to(raw_dir).as_posix())
                info = path.lstat()
            except (OSError, ValueError) as exc:
                issues.append(Issue("SOURCE_SCAN_FAILED", str(exc), location={"name": name}))
                continue
            if _entry_is_link(info):
                issues.append(Issue("SOURCE_LINK_SKIPPED", "Linked source entry skipped", severity="warning", location={"path": relative}))
                continue
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN:
                continue
            entries[_path_key(relative)].append((path, relative, info.st_mode))
        subdirectories.clear()
        for _, group in sorted(entries.items()):
            if len(group) > 1:
                issues.append(Issue("SOURCE_PATH_COLLISION", "Source entries collide after case or Unicode normalization",
                                    location={"paths": [path for _, path, _ in group]}))
                continue
            path, relative, mode = group[0]
            if stat.S_ISDIR(mode):
                subdirectories.append(path.name)
            elif stat.S_ISREG(mode):
                files[relative] = path
    return files, issues


def _fingerprint(path: Path, raw_dir: Path) -> str:
    real_path = path.resolve(strict=True)
    before = path.lstat()
    if _entry_is_link(before) or not stat.S_ISREG(before.st_mode) or real_path != path or not real_path.is_relative_to(raw_dir):
        raise OSError("source is no longer a regular file inside the raw root")
    digest = hash_file(real_path)
    after = path.lstat()
    signature = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    if signature != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise OSError("source changed while computing its file hash")
    return digest


def discover(
    raw_dir: Path,
    inventory_path: Path | None,
    overrides: dict,
    prior_records: list[dict],
    *,
    approve_unlisted: bool = False,
) -> tuple[list[SourceFile], list[Issue]]:
    """Discover source files and reconcile identity, provenance and current approvals."""
    try:
        if not isinstance(approve_unlisted, bool):
            raise ValueError("approve_unlisted must be a boolean")
        policies = _document_overrides(overrides)
        previous_paths, previous_hashes, registered_ids = _prior_sources(prior_records)
    except (TypeError, AttributeError, ValueError) as exc:
        return [], [Issue("SOURCE_CONFIGURATION_INVALID", str(exc))]
    try:
        inventory_path = inventory_path.resolve(strict=True) if inventory_path is not None else None
        inventory = _inventory_rows(inventory_path)
    except Exception as exc:
        # Workbook readers raise different errors for malformed ZIP, XML and worksheets.
        return [], [Issue("INVENTORY_INVALID", f"{type(exc).__name__}: {exc}")]
    try:
        if _entry_is_link(raw_dir.lstat()) or not raw_dir.is_dir():
            raise ValueError("raw_dir must be a regular directory")
        raw_dir = raw_dir.resolve(strict=True)
    except (OSError, ValueError) as exc:
        return [], [Issue("SOURCE_ROOT_INVALID", str(exc))]

    files, issues = _scan(raw_dir, inventory_path)
    observed_paths = {_path_key(path) for path in files}
    current_hashes = defaultdict(list)
    source_hashes = {}
    for relative, path in sorted(files.items()):
        try:
            digest = _fingerprint(path, raw_dir)
        except (OSError, RuntimeError) as exc:
            issues.append(Issue("SOURCE_HASH_FAILED", str(exc), location={"path": relative}))
            continue
        source_hashes[relative] = digest
        current_hashes[digest].append(relative)
    for paths in current_hashes.values():
        if len(paths) > 1:
            issues.append(Issue("DUPLICATE_FILE_HASH", "Source files have identical bytes", severity="warning",
                                location={"paths": paths}))

    candidates = defaultdict(list)
    for relative, digest in source_hashes.items():
        key = _path_key(relative)
        policy = policies.get(key, {})
        previous = previous_paths.get(key, [])
        explicit_id = policy.get("doc_id")
        if previous and explicit_id and previous[-1]["doc_id"] != explicit_id:
            issues.append(Issue("DOCUMENT_ID_CONFLICT", "Override changes the registered doc_id", location={"path": relative}))
            continue
        ambiguous = False
        if not previous:
            moves = [record for record in previous_hashes[digest] if record["path_key"] not in observed_paths]
            if explicit_id:
                moves = [record for record in moves if record["doc_id"] == explicit_id]
            if len({record["doc_id"] for record in moves}) == 1 and (len(current_hashes[digest]) == 1 or explicit_id):
                previous = moves
            elif moves:
                ambiguous = True
                issues.append(Issue("SOURCE_RENAME_AMBIGUOUS", "Prior source identity needs a document override",
                                    severity="warning", location={"path": relative}))
        registered_id = previous[-1]["doc_id"] if previous else None
        doc_id = explicit_id or registered_id or "D_" + hashlib.sha256(key.encode()).hexdigest()[:24]
        if registered_ids.get(doc_id.casefold(), doc_id) != doc_id:
            issues.append(Issue("DOCUMENT_ID_CONFLICT", "Source doc_id collides with a previous record", location={"path": relative}))
            continue

        same_bytes = next((record for record in reversed(previous) if record["file_hash"] == digest), {})
        metadata = {**same_bytes.get("metadata", {})}
        metadata.pop("external_api_approved", None)
        inventory_row = inventory.get(key)
        if inventory_row is None and same_bytes:
            moved_row = inventory.get(same_bytes["path_key"])
            if moved_row and moved_row["digest"] == digest:
                inventory_row = moved_row
        if inventory_row:
            metadata.update(inventory_row["metadata"])
        metadata.update(policy.get("metadata", {}))
        metadata.setdefault("document_title", Path(relative).stem)
        metadata.setdefault("document_type", _DOCUMENT_TYPES.get(metadata.get("business_category"), "general"))
        sensitivity_sources = [metadata, *(record.get("metadata", {}) for record in previous)]
        if inventory_row:
            sensitivity_sources.append(inventory_row["metadata"])
        restricted = any(str(values.get("sensitivity_level", "")).strip().casefold() in {"高", "high", "restricted"}
                         for values in sensitivity_sources)
        approval = policy.get("approval_status", "pending")
        unlisted = inventory_row is None and not metadata.get("inventory_file_id")
        if "approval_status" not in policy and approve_unlisted and unlisted and not ambiguous and not restricted:
            approval = "approved"
        if inventory_row and inventory_row["digest"] != digest:
            issues.append(Issue("INVENTORY_HASH_MISMATCH", "File bytes differ from the inventory SHA-256 or the inventory hash is invalid",
                                location={"path": relative, "inventory_path": inventory_row["path"]}))
            if approval == "approved":
                approval = "pending"
        source = SourceFile(
            path=files[relative], relative_path=relative, doc_id=doc_id, file_hash=digest,
            metadata=metadata, parser_options=policy.get("parser_options", same_bytes.get("parser_options", {})),
            legacy_chunks=policy.get("legacy_chunks", same_bytes.get("legacy_chunks", {})), approval_status=approval,
        )
        candidates[doc_id.casefold()].append(source)

    sources = []
    for group in candidates.values():
        if len(group) > 1:
            issues.append(Issue("DOCUMENT_ID_CONFLICT", "Multiple source paths resolve to the same doc_id",
                                location={"doc_id": group[0].doc_id, "paths": [source.relative_path for source in group]}))
            continue
        sources.append(group[0])
    return sources, issues
