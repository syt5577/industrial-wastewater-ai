from pathlib import Path
import hashlib
import json
import os
import re
from tempfile import TemporaryDirectory


def collect_file_metadata(data_path: Path):
    if not data_path.is_dir():
        raise FileNotFoundError(f"目录不存在: {data_path}")
    file_metadata = []
    for file in sorted(data_path.glob('*_documents.json')):
        file_name = file.name
        file_size = file.stat().st_size
        file_time = file.stat().st_mtime
        file_metadata.append(
        {'file_name': file_name,
        'file_size': file_size,
        'file_time': file_time,}
            )
    return file_metadata
def generate_metadata_hash(metadata):
    metadata_hash_file = json.dumps(metadata)
    metadata_hash = hashlib.sha256(metadata_hash_file.encode('utf-8')).hexdigest()
    return metadata_hash

def save_manifest(index_path:Path,matahash:str):
    manifest_index = index_path/'manifest.json'
    manifest_date = {
        'metadata_hash': matahash
    }
    index_path.mkdir(parents=True, exist_ok=True)
    with open(manifest_index, 'w', encoding='utf-8') as f:
        json.dump(manifest_date,f,ensure_ascii=False, indent=2)

def load_manifest(index_path:Path):
    manifest_index = index_path/'manifest.json'
    if not manifest_index.exists():
        return None
    with open(manifest_index, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('metadata_hash', None)

def is_index_valid(index_path: Path, current_hash: str):
    if not (index_path/'index.faiss').exists() or not (index_path/'index.pkl').exists():
        return False
    saved_hash = load_manifest(index_path)
    return saved_hash == current_hash




SNAPSHOT_INDEX_SCHEMA = 1


def _read_snapshot_index(directory: Path, fingerprint: str, count: int):
    import faiss

    manifest_path = directory / "manifest.json"
    if manifest_path.is_symlink():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            not isinstance(manifest, dict)
            or manifest.get("fingerprint") != fingerprint
            or manifest.get("count") != count
        ):
            return None
        index_hash = manifest.get("index_sha256")
        if not isinstance(index_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", index_hash):
            return None
        index_path = directory / f"{index_hash}.faiss"
        if index_path.is_symlink():
            return None
        with index_path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != index_hash:
                return None
            file.seek(0)
            index = faiss.read_index(faiss.PyCallbackIOReader(file.read))
    except (OSError, UnicodeError, ValueError, RuntimeError):
        return None
    if index.ntotal != count or index.metric_type != faiss.METRIC_L2:
        return None
    return index


def _save_snapshot_index(directory: Path, fingerprint: str, index):
    import faiss

    with TemporaryDirectory(prefix=".build-", dir=directory) as staging:
        staged_index = Path(staging) / "index.faiss"
        with staged_index.open("w+b") as file:
            faiss.write_index(index, faiss.PyCallbackIOWriter(file.write))
            file.flush()
            os.fsync(file.fileno())
            file.seek(0)
            index_hash = hashlib.file_digest(file, "sha256").hexdigest()
        os.replace(staged_index, directory / f"{index_hash}.faiss")

        manifest = {
            "fingerprint": fingerprint,
            "count": index.ntotal,
            "index_sha256": index_hash,
        }
        staged_manifest = Path(staging) / "manifest.json"
        with staged_manifest.open("w", encoding="utf-8") as file:
            json.dump(manifest, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(staged_manifest, directory / "manifest.json")


def load_or_build_snapshot_index(documents, embeddings, embedding_options: dict, index_root: Path):
    """Use native FAISS artifacts from a local cache tied to ordered child rows."""
    from langchain_community.docstore.in_memory import InMemoryDocstore
    from langchain_community.vectorstores import FAISS
    from src.retrieval import build_faiss

    ids = [doc.metadata["chunk_id"] for doc in documents]
    if len(set(ids)) != len(ids):
        raise ValueError("向量索引的文档映射含有重复 chunk_id。")
    child_sha = getattr(documents, "child_sha256", None)
    if child_sha is None:
        child_sha = generate_metadata_hash([(doc.metadata["chunk_id"], doc.page_content) for doc in documents])
    check_current = getattr(documents, "assert_current", lambda: None)
    fingerprint_payload = {
        "schema_version": SNAPSHOT_INDEX_SCHEMA,
        "child_sha256": child_sha,
        "embedding": embedding_options,
        "distance_strategy": "EUCLIDEAN_DISTANCE",
        "normalize_l2": False,
    }
    fingerprint_input = json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(fingerprint_input.encode("utf-8")).hexdigest()
    directory = index_root.expanduser().resolve() / fingerprint
    if directory.is_symlink():
        raise ValueError("FAISS 缓存目录禁止使用符号链接。")

    check_current()
    index = _read_snapshot_index(directory, fingerprint, len(documents))
    if index is None:
        directory.mkdir(parents=True, exist_ok=True)
        built = build_faiss(documents, embeddings)
        index = built.index
        if index.ntotal != len(ids) or [
            built.docstore.search(built.index_to_docstore_id[i]).metadata["chunk_id"] for i in range(len(ids))
        ] != ids:
            raise ValueError("FAISS 向量数或文档映射与语料不一致。")
        check_current()
        _save_snapshot_index(directory, fingerprint, index)

    docs_by_id = {doc.metadata["chunk_id"]: doc for doc in documents}
    return FAISS(
        embeddings,
        index,
        InMemoryDocstore(docs_by_id),
        dict(enumerate(ids)),
    )


if __name__ == "__main__":
    data_path = Path(__file__).resolve().parent.parent/'data'/'processed'
    index_path =Path(__file__).resolve().parent.parent/'data'/'faiss_index'
    json_metadata = collect_file_metadata(data_path)
    current_hash = generate_metadata_hash(json_metadata)
    print(f"当前数据哈希值: {current_hash}")
    saved_hash = load_manifest(index_path)
    if saved_hash:
        print(f"已保存的哈希值: {saved_hash}")
    else:
        print("未找到已保存的哈希值。")
    print(f'索引是否有效: {is_index_valid(index_path, current_hash)}')
