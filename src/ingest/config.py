"""Load portable TOML configuration independently of the application."""

from dataclasses import dataclass, field
from pathlib import Path
import tomllib


@dataclass(frozen=True)
class Settings:
    raw_dir: Path
    output_dir: Path
    inventory_path: Path | None
    approve_unlisted: bool
    archive_originals: bool
    documents: dict
    parsers: dict
    chunking: dict
    ocr: dict
    multimodal: dict = field(default_factory=dict)
    publish_policy: str = "strict"


def _table(config: dict, key: str) -> dict:
    value = config.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"[{key}] must be a table")
    return value


def _path(base: Path, value, key: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"ingestion.{key} must be a path")
    return (base / value).resolve()


def load_settings(path: Path) -> Settings:
    path = path.resolve()
    with path.open("rb") as stream:
        config = tomllib.load(stream)

    allowed = {"ingestion", "documents", "parsers", "chunking", "ocr", "multimodal"}
    if unknown := set(config) - allowed:
        raise ValueError(f"unknown configuration tables: {', '.join(sorted(unknown))}")
    options = _table(config, "ingestion")
    if unknown := set(options) - {"raw_dir", "output_dir", "inventory", "approve_unlisted", "archive_originals", "publish_policy"}:
        raise ValueError(f"unknown ingestion options: {', '.join(sorted(unknown))}")

    raw_dir = _path(path.parent, options.get("raw_dir"), "raw_dir")
    output_dir = _path(path.parent, options.get("output_dir"), "output_dir")
    if output_dir.is_relative_to(raw_dir) or raw_dir.is_relative_to(output_dir):
        raise ValueError("raw_dir and output_dir must be separate directory trees")

    inventory_path = _path(path.parent, options["inventory"], "inventory") if "inventory" in options else None
    approve_unlisted = options.get("approve_unlisted", False)
    archive_originals = options.get("archive_originals", False)
    if type(approve_unlisted) is not bool:
        raise ValueError("approve_unlisted must be boolean")
    if type(archive_originals) is not bool:
        raise ValueError("archive_originals must be boolean")

    publish_policy = options.get("publish_policy", "strict")
    if publish_policy not in ("strict", "partial"):
        raise ValueError("ingestion.publish_policy must be strict or partial")

    parsers = _table(config, "parsers")
    parser_names = {"pdf", "docx", "xlsx", "txt", "md", "markdown"}
    if set(parsers) - parser_names or any(not isinstance(profile, dict) for profile in parsers.values()):
        raise ValueError("[parsers] must contain supported format profiles")
    if parsers.get("docx", {}).get("embedded_object_policy", "strict") not in ("strict", "warn"):
        raise ValueError("parsers.docx.embedded_object_policy must be strict or warn")
    from .multimodal import load_multimodal

    multimodal = _table(config, "multimodal")
    load_multimodal(multimodal)
    return Settings(
        raw_dir, output_dir, inventory_path, approve_unlisted, archive_originals,
        _table(config, "documents"), parsers, _table(config, "chunking"), _table(config, "ocr"),
        multimodal, publish_policy,
    )
