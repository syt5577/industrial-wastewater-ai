from datetime import date
import hashlib
import json
import os
from pathlib import Path

from langchain_core.documents import Document

from src.ingest.validate import image_is_reviewed
from src.ingest.publish import DATA_FILES, DIGEST_RE, SCHEMA_VERSION, read_pointer


def load_documents(processed_dir):
    all_documents = []
    processed_dir = Path(processed_dir)
    for file_path in sorted(processed_dir.glob('*_documents.json')):
        with open(file_path,"r",encoding="utf-8") as f:
            records = json.load(f)
        docs = [
            Document(
                page_content = item['page_content'],
                metadata = item['metadata']
            )
        for item in records]
        all_documents.extend(docs)
    unique_docs = []
    seen = set()
    for doc in all_documents:
        chunk_id = doc.metadata['chunk_id']
        if chunk_id not in seen:
            unique_docs.append(doc)
            seen.add(chunk_id)
    return unique_docs


class IngestionUnavailableError(RuntimeError):
    """The configured ingestion corpus cannot be served."""


def assert_external_api_allowed() -> None:
    if os.getenv("RAG_ALLOW_EXTERNAL_API") != "1":
        raise IngestionUnavailableError(
            "启用入库语料前，需显式设置 RAG_ALLOW_EXTERNAL_API=1 授权外部模型调用。"
        )


def assert_ingestion_serving_allowed(root: Path) -> None:
    marker = root / "SERVING_BLOCKED"
    if marker.exists() or marker.is_symlink():
        raise IngestionUnavailableError("入库语料已暂停服务，待重新发布。")


def _current_snapshot(root: Path) -> str:
    assert_ingestion_serving_allowed(root)
    try:
        snapshot_id = read_pointer(root)
    except (OSError, ValueError) as error:
        raise IngestionUnavailableError("无法读取有效的入库语料 CURRENT。") from error
    if snapshot_id is None:
        raise IngestionUnavailableError("入库语料尚未发布 CURRENT。")
    return snapshot_id


class SnapshotDocuments(list):
    """Ordered child chunks and the pinned release that owns them."""

    def __init__(self, documents, root: Path, snapshot_id: str, child_sha256: str, parent_contents):
        super().__init__(documents)
        self.root = root
        self.snapshot_id = snapshot_id
        self.child_sha256 = child_sha256
        self.parent_contents = parent_contents
        effective_expiries = (
            date.fromisoformat(value)
            for document in self
            if (value := document.metadata.get("expiry_date")) is not None
        )
        try:
            self.expiry_date = min(effective_expiries, default=None)
        except (TypeError, ValueError) as error:
            raise IngestionUnavailableError("入库语料的 expiry_date 格式无效。") from error

    def assert_current(self) -> None:
        if _current_snapshot(self.root) != self.snapshot_id:
            raise IngestionUnavailableError("入库语料已切换，请重新加载 RAG 资源。")
        if self.expiry_date and date.today() > self.expiry_date:
            raise IngestionUnavailableError("入库语料中有文档已过有效期，请重新发布。")


def _read_snapshot_records(directory: Path, name: str, descriptor):
    if not isinstance(descriptor, dict):
        raise IngestionUnavailableError(f"入库清单缺少 {name}。")
    expected_hash = descriptor.get("sha256")
    expected_count = descriptor.get("records")
    if (
        not isinstance(expected_hash, str)
        or not DIGEST_RE.fullmatch(expected_hash)
        or type(expected_count) is not int
        or expected_count < 0
    ):
        raise IngestionUnavailableError(f"入库清单中 {name} 的校验信息无效。")

    path = directory / name
    if path.is_symlink():
        raise IngestionUnavailableError(f"入库产物 {name} 禁止使用符号链接。")
    digest = hashlib.sha256()
    count = 0
    try:
        with path.open("rb") as file:
            for count, line in enumerate(file, 1):
                digest.update(line)
                try:
                    record = json.loads(line.decode("utf-8"))
                except (UnicodeError, ValueError) as error:
                    raise IngestionUnavailableError(
                        f"入库产物 {name} 第 {count} 行格式无效。"
                    ) from error
                if not isinstance(record, dict):
                    raise IngestionUnavailableError(f"入库产物 {name} 第 {count} 行不是 JSON 对象。")
                yield record
    except OSError as error:
        raise IngestionUnavailableError(f"无法读取入库产物 {name}。") from error
    if digest.hexdigest() != expected_hash or count != expected_count:
        raise IngestionUnavailableError(f"入库产物 {name} 的校验和或记录数与清单不符。")


def _chunk_fields(record, name: str):
    text = record.get("page_content")
    metadata = record.get("metadata")
    if not isinstance(text, str) or not text.strip() or not isinstance(metadata, dict):
        raise IngestionUnavailableError(f"{name} 含无效的 page_content 或 metadata。")
    if not image_is_reviewed(metadata):
        raise IngestionUnavailableError("入库语料含未复核的图片证据。")
    parent_id = metadata.get("parent_id")
    if not isinstance(parent_id, str) or not parent_id.strip():
        raise IngestionUnavailableError(f"{name} 缺少 parent_id。")
    return text, metadata, parent_id


def load_ingestion_snapshot(root: Path) -> SnapshotDocuments:
    root = root.expanduser().resolve()
    snapshot_id = _current_snapshot(root)
    directory = root / "snapshots" / snapshot_id
    manifest_path = directory / "manifest.json"
    if directory.resolve() != directory or manifest_path.is_symlink():
        raise IngestionUnavailableError("入库快照和清单必须位于配置的快照目录。")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise IngestionUnavailableError("无法读取入库快照清单。") from error
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != SCHEMA_VERSION
        or manifest.get("snapshot_id") != snapshot_id
        or not isinstance(manifest.get("files"), dict)
        or set(manifest["files"]) != set(DATA_FILES)
    ):
        raise IngestionUnavailableError("入库快照清单与当前快照不匹配。")

    files = manifest["files"]
    documents_name, parents_name, children_name = DATA_FILES
    sources = {}
    for record in _read_snapshot_records(directory, documents_name, files[documents_name]):
        metadata = record.get("metadata")
        if not isinstance(metadata, dict):
            raise IngestionUnavailableError("入库文档缺少 metadata。")
        doc_id = metadata.get("doc_id")
        if not isinstance(doc_id, str) or not doc_id.strip() or doc_id in sources:
            raise IngestionUnavailableError("入库文档含缺失或重复的 doc_id。")
        if metadata.get("approval_status") != "approved" or metadata.get("external_api_approved") is not True:
            raise IngestionUnavailableError("入库语料含未经外部模型调用授权的文档。")
        sources[doc_id] = metadata

    parents = {}
    parent_contents = {} if os.getenv("RAG_PARENT_CONTEXT") == "1" else None
    for record in _read_snapshot_records(directory, parents_name, files[parents_name]):
        text, metadata, parent_id = _chunk_fields(record, parents_name)
        if parent_id in parents:
            raise IngestionUnavailableError("入库语料含重复 parent_id。")
        doc_id = metadata.get("doc_id")
        if not isinstance(doc_id, str) or doc_id not in sources:
            raise IngestionUnavailableError("入库语料有父块无法关联到文档。")
        parents[parent_id] = doc_id, metadata.get("revision_id")
        source = sources[doc_id]
        if parent_contents is not None and all(
            metadata.get(key) == source.get(key)
            for key in ("revision_id", "file_hash", "expiry_date", "approval_status", "external_api_approved")
        ):
            parent_contents[parent_id] = text

    children = []
    chunk_ids = set()
    for record in _read_snapshot_records(directory, children_name, files[children_name]):
        text, metadata, parent_id = _chunk_fields(record, children_name)
        chunk_id = metadata.get("chunk_id")
        if not isinstance(chunk_id, str) or not chunk_id.strip() or chunk_id in chunk_ids:
            raise IngestionUnavailableError("入库语料含缺失或重复的 chunk_id。")
        doc_id = metadata.get("doc_id")
        revision_id = metadata.get("revision_id")
        if parents.get(parent_id) != (doc_id, revision_id):
            raise IngestionUnavailableError("入库语料有子块无法关联到其文档的父块。")
        source = sources[doc_id]
        if any(metadata.get(key) != source.get(key) for key in ("revision_id", "file_hash", "expiry_date")):
            raise IngestionUnavailableError("入库语料有子块与文档版本或有效期不匹配。")
        if metadata.get("external_api_approved") is not True:
            raise IngestionUnavailableError("入库语料含未经外部模型调用授权的文档。")
        chunk_ids.add(chunk_id)
        children.append(Document(id=chunk_id, page_content=text, metadata=metadata))

    if not children:
        raise IngestionUnavailableError("入库快照没有可索引的子块。")
    documents = SnapshotDocuments(
        children, root, snapshot_id, files[children_name]["sha256"], parent_contents
    )
    documents.assert_current()
    return documents


