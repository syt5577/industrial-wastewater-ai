from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    severity: str = "error"
    location: dict | None = None


@dataclass(frozen=True)
class SourceFile:
    path: Path
    relative_path: str
    doc_id: str
    file_hash: str
    metadata: dict
    parser_options: dict = field(default_factory=dict)
    legacy_chunks: dict = field(default_factory=dict)
    approval_status: str = "pending"


@dataclass(frozen=True)
class ParsedBlock:
    kind: str
    text: str
    heading_path: tuple[str, ...]
    source_spans: tuple[dict, ...]
    table: dict | None = None
    protected: bool = False
    image: dict | None = None


@dataclass(frozen=True)
class ImageAsset:
    data: bytes | None
    source: dict
    heading_path: tuple[str, ...] = ()
    context: tuple[str, ...] = ()
    origin: str | None = None


@dataclass(frozen=True)
class ParsedDocument:
    blocks: list[ParsedBlock]
    issues: list[Issue]
    images: list[ImageAsset] = field(default_factory=list)
