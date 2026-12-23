"""Find high-confidence Word TOC blocks while retaining original locations."""

from itertools import groupby
import re

from ..models import Issue


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TOC_FIELD = re.compile(r"^\s*TOC(?:\s|$)", re.I)
TOC_STYLE = re.compile(r"^(?:toc|目录)\s*(?:[1-9]|heading|标题)$", re.I)
TOC_TITLE = re.compile(r"^(?:目\s*录|table of contents)$", re.I)
ENTRY = re.compile(
    r"^\s*(\d{1,2}(?:[.．]\d{1,2}){0,5})[.．、]?\s*"
    r"([^\t\n。；;：:＝=<>≤≥%]{1,75}?)(?:\t+|[.·…]{3,})\s*(\d{1,4})\s*$"
)
UNIT = re.compile(r"(?:mg\s*/\s*l|m[³3]\s*/\s*h|℃|kpa|rpm)", re.I)
NON_TOC_CONTENT = {W + tag for tag in (
    "drawing", "pict", "txbxContent", "object", "ins", "del", "moveFrom", "moveTo",
    "footnoteReference", "endnoteReference",
)} | {"{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath",
      "{urn:schemas-microsoft-com:office:office}OLEObject"}


def is_native_toc_container(element):
    if element.tag != W + "sdt":
        return False
    props = element.find(W + "sdtPr")
    if props is None:
        return False
    return any(
        node.get(W + "val", "").strip().casefold() in {"table of contents", "目录"}
        for node in props.iter(W + "docPartGallery")
    )


def _field_paragraph(element, stack, index, completed):
    """Detect TOC fields across paragraphs, including nested PAGEREF fields."""
    seen = {frame["key"] for frame in stack if frame["toc"]}
    simple = outside = False
    for offset, node in enumerate(element.iter()):
        if any(parent.tag == W + "txbxContent" for parent in node.iterancestors()):
            continue
        if node.tag == W + "fldSimple":
            simple |= bool(TOC_FIELD.match(node.get(W + "instr", "")))
        elif node.tag == W + "fldChar":
            action = node.get(W + "fldCharType")
            if action == "begin":
                stack.append({"instruction": "", "toc": False, "separated": False, "key": (index, offset)})
            elif action == "separate" and stack:
                stack[-1]["separated"] = True
            elif action == "end" and stack:
                frame = stack.pop()
                if frame["toc"]:
                    completed.add(frame["key"])
                    seen.add(frame["key"])
        elif node.tag == W + "instrText" and stack and not stack[-1]["separated"]:
            frame = stack[-1]
            frame["instruction"] += node.text or ""
            frame["toc"] = bool(TOC_FIELD.match(frame["instruction"]))
            if frame["toc"]:
                seen.add(frame["key"])
        elif node.tag == W + "t" and (node.text or "").strip():
            in_simple_toc = any(parent.tag == W + "fldSimple" and TOC_FIELD.match(parent.get(W + "instr", ""))
                                for parent in node.iterancestors())
            outside |= not in_simple_toc and not any(frame["toc"] for frame in stack)
    return seen, simple, outside


def _entry(text):
    match = ENTRY.fullmatch(text)
    if match is None:
        return None
    number, title, page = match.groups()
    if not any(character.isalpha() for character in title) or UNIT.search(title):
        return None
    return tuple(int(part) for part in re.split(r"[.．]", number)), int(page)


def classify_toc(elements, document, paragraph_type, positions):
    removed, titles, candidates, issues = {}, set(), {}, []
    stack, completed, fields = [], set(), {}
    blanks, mixed = set(), set()
    paragraph_numbers = {}
    paragraph_number = 0
    first_body_heading = len(elements)
    for index, element in enumerate(elements):
        if is_native_toc_container(element):
            removed[index] = "word_toc_container"
            continue
        if element.tag != W + "p":
            continue
        paragraph_number += 1
        paragraph_numbers[index] = paragraph_number
        paragraph = paragraph_type(element, document)
        style = paragraph.style
        seen, simple, outside = _field_paragraph(element, stack, index, completed)
        style_is_toc = any(TOC_STYLE.fullmatch(value or "") for value in
                           ((style.name, style.style_id) if style is not None else ()))
        content = paragraph.text.strip()
        entry = _entry(content)
        has_other_content = any(node.tag in NON_TOC_CONTENT for node in element.iter())
        if has_other_content and (style_is_toc or seen or simple or TOC_TITLE.fullmatch(content) or entry):
            mixed.add(index)
            issues.append(Issue("docx_toc_uncertain", "Possible TOC paragraph with other content was retained.",
                                "warning", {"kind": "docx", **positions[index], "paragraph": paragraph_number}))
        elif style_is_toc and not ((seen or simple) and outside):
            removed[index] = "word_toc_style"
        elif seen or simple:
            fields[index] = (seen, simple, outside)
        elif TOC_TITLE.fullmatch(content):
            titles.add(index)
        elif not content and not has_other_content:
            blanks.add(index)
        elif entry:
            candidates[index] = entry
        elif style is not None and re.match(r"^(?:heading|标题)\s*[1-9]", style.name or "", re.I):
            first_body_heading = min(first_body_heading, index)

    for index, (seen, simple, outside) in fields.items():
        if not outside and (simple or seen & completed):
            removed[index] = "word_toc_field"
        else:
            issues.append(Issue("docx_toc_uncertain", "Mixed or unclosed TOC field retained.", "warning", {
                "kind": "docx", **positions[index], "paragraph": paragraph_numbers[index],
            }))

    for _, group in groupby(enumerate(candidates), key=lambda pair: pair[1] - pair[0]):
        indices = [index for _, index in group]
        numbers, pages = zip(*(candidates[index] for index in indices))
        previous = indices[0] - 1
        heading = previous in titles or previous in blanks and previous - 1 in titles
        hierarchy = any(len(b) > len(a) and b[:len(a)] == a for a, b in zip(numbers, numbers[1:]))
        ordered = all(a <= b for a, b in zip(pages, pages[1:]))
        numbered = all(a < b for a, b in zip(numbers, numbers[1:]))
        if len(indices) >= 3 and ordered and (heading or (hierarchy and numbered and indices[0] < 40 and indices[-1] < first_body_heading)):
            removed.update(dict.fromkeys(indices, "text_toc_run"))
        else:
            issues.append(Issue("docx_toc_uncertain", "Possible TOC entries were retained.", "warning", {
                "kind": "docx", **positions[indices[0]], "paragraph": paragraph_numbers[indices[0]],
                "blocks": [positions[index]["block"] for index in indices], "count": len(indices),
            }))
    for index in titles:
        if index + 1 in removed or index + 1 in blanks and index + 2 in removed:
            removed[index] = "toc_title"
        else:
            issues.append(Issue("docx_toc_uncertain", "Unconfirmed TOC title was retained.",
                                "warning", {"kind": "docx", **positions[index], "paragraph": paragraph_numbers[index]}))
    if removed:
        issues.append(Issue("docx_toc_removed", "High-confidence TOC blocks excluded from indexing.", "info", {
            "count": len(removed),
            "blocks": [{**positions[index], "paragraph": paragraph_numbers.get(index), "reason": reason}
                       for index, reason in sorted(removed.items())],
        }))
    return removed, titles | fields.keys() | candidates.keys() | mixed, issues
