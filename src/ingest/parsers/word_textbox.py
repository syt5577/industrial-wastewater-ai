"""Extract native Word textbox text and choose one compatibility representation."""

from ..models import Issue


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
WPS = "{http://schemas.microsoft.com/office/word/2010/wordprocessingShape}"
VML = "{urn:schemas-microsoft-com:vml}"
CONTENT = W + "txbxContent"
BOX_TAGS = {CONTENT, WPS + "txbx", WPS + "linkedTxbx", VML + "textbox"}
INLINE = {W + tag for tag in ("p", "r", "hyperlink")}
CONTROL = {W + "tab": "\t", W + "br": "\n", W + "cr": "\n", W + "noBreakHyphen": "‑"}
IGNORABLE = {W + tag for tag in (
    "pPr", "rPr", "bookmarkStart", "bookmarkEnd", "proofErr", "lastRenderedPageBreak",
)}


def has_textboxes(element) -> bool:
    return any(node.tag in BOX_TAGS for node in element.iter())


def is_textbox_drawing(drawing) -> bool:
    if not has_textboxes(drawing):
        return False
    uri = next((node.get("uri") for node in drawing.iter() if node.tag.endswith("}graphicData")), None)
    return (not uri or uri.endswith("/wordprocessingShape")) and not any(
        node.tag.endswith(("}blip", "}imagedata")) for node in drawing.iter()
    )


def _inline_text(node) -> str:
    tag = node.tag
    if tag in INLINE:
        return "".join(_inline_text(child) for child in node)
    if tag == W + "t":
        return node.text or ""
    if tag in CONTROL:
        return CONTROL[tag]
    if tag in IGNORABLE:
        if tag == W + "pPr" and node.find(W + "numPr") is not None:
            raise ValueError("textbox list numbering needs review")
        return ""
    raise ValueError("unsupported textbox inline content")


def _read_box(box) -> str | None:
    content = box if box.tag == CONTENT else box.find(CONTENT)
    if content is None or any(child.tag != W + "p" for child in content):
        return None
    try:
        text = "\n".join(_inline_text(paragraph) for paragraph in content).strip()
    except ValueError:
        return None
    return text or None


def _representations(element):
    if element.tag in BOX_TAGS:
        yield _read_box(element)
        return
    if element.tag == MC + "AlternateContent":
        variants = [list(_representations(branch)) for branch in element
                    if branch.tag in {MC + "Choice", MC + "Fallback"}]
        size = max((len(items) for items in variants), default=0)
        complete = [items for items in variants if len(items) == size and all(item is not None for item in items)]
        if complete and all(items == complete[0] for items in complete):
            yield from complete[0]
        elif size:
            # Divergent alternatives or partial text require a source check.
            yield from [None] * size
        return
    for child in element:
        yield from _representations(child)


def read_textboxes(element, source: dict, issues: list[Issue], *, warn: bool) -> list[dict]:
    boxes = []
    for number, text in enumerate(_representations(element), 1):
        position = {**source, "text_box": number}
        if text is None:
            issues.append(Issue(
                "docx_textbox_unreadable", "Word text box could not be read unambiguously; review the original.",
                "warning" if warn else "error", position,
            ))
        else:
            boxes.append({"text": text, "source": position})
    return boxes
