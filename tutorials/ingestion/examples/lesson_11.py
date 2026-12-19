"""校验文档、父块和子块能否组成一份可发布的语料。"""

import logging


def _index(rows: list[dict], key: str, issues: list[dict]) -> dict:
    indexed = {}
    for row in rows:
        metadata = row.get("metadata") if isinstance(row, dict) else None
        identity = metadata.get(key) if isinstance(metadata, dict) else None
        if not isinstance(identity, str) or not identity.strip():
            _error(issues, "MISSING_ID", key)
        elif identity in indexed:
            _error(issues, "DUPLICATE_ID", identity)
        else:
            indexed[identity] = row
    return indexed


def _error(issues: list[dict], code: str, identity: str) -> None:
    issues.append({"code": code, "entity_id": identity, "severity": "error"})


def _document_link(metadata: dict) -> tuple:
    return metadata.get("doc_id"), metadata.get("revision_id")


def validate(documents: list[dict], parents: list[dict], children: list[dict]) -> list[dict]:
    issues = []
    by_doc = _index(documents, "doc_id", issues)
    by_parent = _index(parents, "parent_id", issues)
    by_child = _index(children, "chunk_id", issues)
    docs_in_use, parents_in_use = set(), set()

    if not by_doc or not by_child:
        _error(issues, "EMPTY_CORPUS", "语料")

    for doc_id, row in by_doc.items():
        revision = row["metadata"].get("revision_id")
        if not isinstance(revision, str) or not revision.strip():
            _error(issues, "MISSING_REVISION", doc_id)

    for is_child, group in ((False, by_parent), (True, by_child)):
        for identity, row in group.items():
            content = row.get("page_content")
            if not isinstance(content, str) or not content.strip():
                _error(issues, "EMPTY_CHUNK", identity)
            doc_id, revision = _document_link(row["metadata"])
            document = by_doc.get(doc_id) if isinstance(doc_id, str) else None
            if document is None or revision != document["metadata"].get("revision_id"):
                _error(issues, "DOCUMENT_LINK", identity)
                continue
            if is_child:
                parent_id = row["metadata"].get("parent_id")
                parent = by_parent.get(parent_id) if isinstance(parent_id, str) else None
                if parent is None or _document_link(parent["metadata"]) != (doc_id, revision):
                    _error(issues, "PARENT_LINK", identity)
                else:
                    docs_in_use.add(doc_id)
                    parents_in_use.add(parent_id)

    for doc_id in sorted(by_doc.keys() - docs_in_use):
        _error(issues, "EMPTY_DOCUMENT", doc_id)
    for parent_id in sorted(by_parent.keys() - parents_in_use):
        _error(issues, "EMPTY_PARENT", parent_id)
    return issues


def log_issues(issues: list[dict], logger: logging.Logger) -> None:
    for issue in issues:
        logger.error("%s %s", issue["code"], issue["entity_id"])


def demo_corpus(child_text: str) -> tuple[list[dict], list[dict], list[dict]]:
    doc = {"doc_id": "DEMO-01", "revision_id": "DEMO-01-v1"}
    doc_row = {"metadata": doc}
    parent = {"metadata": {**doc, "parent_id": "P1"}, "page_content": "青禾一号厂示例规程"}
    child = {"metadata": {**doc, "parent_id": "P1", "chunk_id": "C1"}, "page_content": child_text}
    return [doc_row], [parent], [child]


def demo() -> None:
    issues = validate(*demo_corpus("   "))
    logging.basicConfig(format="%(levelname)s %(message)s")
    log_issues(issues, logging.getLogger(__name__))
    print("发布检查：" + ("阻止发布" if issues else "通过"))


if __name__ == "__main__":
    demo()
