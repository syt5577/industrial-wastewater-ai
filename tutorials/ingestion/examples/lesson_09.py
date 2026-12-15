"""用原始文件的字节哈希对比内容版本。"""

from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory


def hash_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def revision_id(doc_id: str, file_hash: str) -> str:
    if not doc_id.strip() or "@" in doc_id:
        raise ValueError("doc_id 必须非空且不可包含 @")
    if not re.fullmatch(r"[0-9a-f]{64}", file_hash):
        raise ValueError("file_hash 必须是小写十六进制 SHA-256 摘要")
    return f"{doc_id}@{file_hash}"


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        original = Path(folder) / "青禾接收说明.txt"
        renamed = Path(folder) / "重命名的同一份说明.txt"
        revised = Path(folder) / "青禾接收说明修订版.txt"
        original.write_bytes("COD ≤ 120 mg/L，适用于常规接收。\n".encode("utf-8"))
        renamed.write_bytes(original.read_bytes())
        revised.write_bytes(original.read_bytes() + "修订补充：保留复核记录。\n".encode("utf-8"))
        doc_id = "D_QH01"
        old = revision_id(doc_id, hash_file(original))
        same = revision_id(doc_id, hash_file(renamed))
        new = revision_id(doc_id, hash_file(revised))
        print(f"哈希位数：{len(hash_file(original))}")
        print(f"同字节换名，内容版本相同：{old == same}")
        print(f"内容变更，内容版本改变：{old != new}")
        print(f"新旧版本使用同一业务文档 ID：{old.split('@')[0] == new.split('@')[0]}")
