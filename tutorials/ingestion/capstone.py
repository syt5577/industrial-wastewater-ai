"""将各课的函数接起来，发布与检索一套合成文档快照。"""

import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .examples.lesson_02 import scan_files
from .examples.lesson_04 import parse
from .examples.lesson_05 import normalize_text
from .examples.lesson_06 import chunk_text
from .examples.lesson_07 import chunk_table
from .examples.lesson_08 import make_parent_child
from .examples.lesson_09 import hash_file, revision_id
from .examples.lesson_10 import processing_key, read_cache, write_cache
from .examples.lesson_11 import validate
from .examples.lesson_13 import publish_snapshot
from .examples.lesson_14 import search_current


LOG = logging.getLogger(__name__)
FORMATS = {".txt", ".docx", ".xlsx", ".pdf"}
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "capstone"


def _table_children(block, source_file):
    rows = block["rows"]
    if len(rows) < 2 or not rows[0] or any(not str(value or "").strip() for value in rows[0]):
        raise ValueError("教学表格必须有一行完整表头和至少一行数据")
    if any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("表格列数不一致")
    source = block["source"]
    header_row = 1
    if "sheet" in source:
        if any(isinstance(value, str) and value.startswith("=") for row in rows for value in row):
            raise ValueError("教学解析无法核验 Excel 公式结果")
        header_row = int(re.search(r"\d+$", block["cell_addresses"][0][0]).group())
    formatted = [["" if value is None else str(value) for value in row] for row in rows]
    title = " / ".join(block.get("heading_path", [])) or source.get("sheet", "")
    table = {
        "title": title or source_file,
        "source_file": source_file,
        "sheet": source.get("sheet"),
        "header_row": header_row,
        "headers": formatted[0],
        "rows": formatted[1:],
    }
    return chunk_table(table, rows_per_chunk=2)


def _chunks_for_block(block, metadata):
    source = block["source"]
    heading = " / ".join(block.get("heading_path", []))
    original = normalize_text(block["text"])
    if heading and heading != original:
        original = f"{heading}\n\n{original}"
    if not original.strip():
        raise ValueError("解析块没有正文")
    table_children = _table_children(block, metadata["source_file"]) if block["kind"] == "table" else []
    texts = (
        [row["page_content"] for row in table_children]
        if table_children else [
            f"{heading}\n{part}" if heading and part != heading else part
            for part in chunk_text(block["text"], strategy="section")
        ]
    )
    parent, children = make_parent_child(
        metadata["doc_id"], metadata["revision_id"], original,
        source_file=metadata["source_file"], source_anchor=json.dumps(source, sort_keys=True),
        child_texts=texts,
    )

    for row in [parent, *children]:
        row["metadata"].update(metadata, source=source, content_type="table" if table_children else "text")
    for row, table in zip(children, table_children):
        location = {**source, **{key: value for key, value in table["metadata"].items()
                                if key in {"header_row", "row_start", "row_end"}}}
        row["metadata"]["source"] = location
    return parent, children


def _prepare(path, metadata):
    try:
        blocks = parse(path)
    except ImportError:
        raise
    except Exception as error:
        # 第三方解析器的异常类型不同，在解析边界统一记录。
        raise ValueError(f"解析失败（{type(error).__name__}）") from error
    if not blocks or any(block["kind"] == "needs_review" for block in blocks):
        raise ValueError("空文档或存在需要人工识别的页面")
    parents, children = [], []
    for block in blocks:
        if block["kind"] == "heading":
            continue
        parent, child_rows = _chunks_for_block(block, metadata)
        parents.append(parent)
        children.extend(child_rows)
    if hash_file(path) != metadata["file_hash"]:
        raise ValueError("原件在解析期间发生变化")
    return {"documents": [{"metadata": metadata}], "parents": parents, "children": children}


def build(raw: Path, output: Path, *, registered_ids=None, rules_version="v1") -> dict:
    raw, output = raw.resolve(), output.resolve()
    if output.is_relative_to(raw) or raw.is_relative_to(output):
        raise ValueError("原件与输出必须使用独立目录")
    registered_ids = registered_ids or {}
    paths = scan_files(raw, FORMATS)
    summary = {"processed": 0, "skipped": 0, "issues": [], "snapshot_id": None}
    corpus = {"documents": [], "parents": [], "children": []}

    for path in paths:
        relative = path.relative_to(raw).as_posix()
        stage = "计算指纹"
        try:
            file_hash = hash_file(path)
            path_id = "DEMO-" + sha256(relative.encode("utf-8")).hexdigest()[:16]
            doc_id = registered_ids.get(relative, path_id)
            metadata = {
                "doc_id": doc_id, "revision_id": revision_id(doc_id, file_hash), "file_hash": file_hash,
                "document_title": path.stem, "source_file": path.name, "source_relpath": relative,
            }
            key = processing_key(file_hash, metadata, rules_version)
            stage = "读取缓存"
            payload = read_cache(output / "cache", key)
            if payload is None:
                stage = "解析、切片和校验"
                payload = _prepare(path, metadata)
                if issues := validate(**payload):
                    summary["issues"].extend({"path": relative, **issue} for issue in issues)
                    continue
                stage = "保存缓存"
                write_cache(output / "cache", key, payload)
                summary["processed"] += 1
            else:
                summary["skipped"] += 1
            for name in corpus:
                corpus[name].extend(payload[name])
        except (OSError, ImportError, TypeError, ValueError, KeyError, RuntimeError) as error:
            LOG.warning("%s 文件 %s 失败：%s", stage, relative, type(error).__name__)
            summary["issues"].append({"path": relative, "stage": stage, "message": str(error)})

    if summary["issues"]:
        return summary
    if not paths:
        summary["issues"].append({"message": "没有受支持的教学原件"})
        return summary
    summary["issues"] = validate(**corpus)
    if not summary["issues"]:
        summary["snapshot_id"] = publish_snapshot(output, **corpus)
    return summary


def _show_hits(hits):
    for hit in hits:
        record = hit["record"]
        metadata = record["metadata"]
        print(f"{metadata['chunk_id']} | {metadata['source_file']} | {metadata['source']}")
        print(record["page_content"])


def main() -> int:
    parser = argparse.ArgumentParser(description="教学入库管道，使用虚构原件")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("build", help="增量构建并发布教学快照")
    run.add_argument("raw", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--registry", type=Path)
    run.add_argument("--rules-version", default="v1")
    query = commands.add_parser("search", help="从当前快照检索子块")
    query.add_argument("output", type=Path)
    query.add_argument("query")
    commands.add_parser("demo", help="在临时目录运行两次并查询")
    args = parser.parse_args()

    try:
        if args.command == "demo":
            with TemporaryDirectory(prefix="tutorial-ingest-") as folder:
                output = Path(folder)
                registry = json.loads((FIXTURES / "registry.json").read_text(encoding="utf-8"))
                first = build(FIXTURES, output, registered_ids=registry)
                second = build(FIXTURES, output, registered_ids=registry)
                if first["issues"] or second["issues"]:
                    raise ValueError(first["issues"] + second["issues"])
                print(f"首次处理 {first['processed']} 份，重跑复用 {second['skipped']} 份。")
                print(f"快照相同：{first['snapshot_id'] == second['snapshot_id']}")
                _show_hits(search_current(output, "COD")[:1])
        elif args.command == "search":
            _show_hits(search_current(args.output, args.query))
        else:
            registry = json.loads(args.registry.read_text(encoding="utf-8")) if args.registry else {}
            if not isinstance(registry, dict):
                raise ValueError("编号登记表必须是路径到编号的 JSON 对象")
            result = build(args.raw, args.output, registered_ids=registry, rules_version=args.rules_version)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(bool(result["issues"]))
    except (OSError, TypeError, ValueError) as error:
        parser.exit(1, f"失败：{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
