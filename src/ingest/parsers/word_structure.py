"""Recognize safe Word containers and inspect inert OLE preview relationships."""

from io import BytesIO
import re

from ..models import ImageAsset, Issue
from .word_textbox import BOX_TAGS, MC
from .word_toc import W, is_native_toc_container


OLE = "{urn:schemas-microsoft-com:office:office}OLEObject"
VML_IMAGE = "{urn:schemas-microsoft-com:vml}imagedata"
BLIP = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
LAYOUT = {W + tag for tag in ("bookmarkStart", "bookmarkEnd", "proofErr",
                              "permStart", "permEnd", "commentRangeStart", "commentRangeEnd")}
OLE_TAGS = {W + "object", OLE}
REVISION_TAGS = {W + tag for tag in ("ins", "del", "moveFrom", "moveTo")}
GRAPHIC_TAGS = {W + "drawing", W + "pict"} | OLE_TAGS | BOX_TAGS
NON_TEXT_INLINE = LAYOUT | REVISION_TAGS | GRAPHIC_TAGS | {
    W + "pPr", "{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath",
}


def xml_location(node):
    namespace, _, tag = node.tag.rpartition("}")
    return {"xml_tag": tag, "xml_namespace": namespace.removeprefix("{")}


def content_nodes(element, *, cell=False):
    """Yield blocks and their 1-based XML paths. Keep native TOCs intact."""
    def walk(container, prefix=()):
        for index, node in enumerate(container, 1):
            if not isinstance(node.tag, str):
                continue
            path = (*prefix, index)
            if node.tag == W + "sdt" and not is_native_toc_container(node):
                content = node.find(W + "sdtContent")
                allowed = {W + "sdtPr", W + "sdtEndPr", W + "sdtContent"}
                if content is not None and sum(child.tag == W + "sdtContent" for child in node) == 1 and all(
                    not isinstance(child.tag, str) or child.tag in allowed for child in node
                ):
                    yield from walk(content, (*path, node.index(content) + 1))
                    continue
            if cell and node.tag == W + "tcPr":
                continue
            yield node, path
    return list(walk(element))


def _drawing_alternatives(node):
    """Leave drawing-only alternatives to the existing image and textbox readers."""
    if node.tag != MC + "AlternateContent":
        return False
    parts = []
    for branch in node:
        if branch.tag not in {MC + "Choice", MC + "Fallback"}:
            return False
        for child in branch:
            if child.tag == W + "r":
                parts.extend(item.tag for item in child if item.tag != W + "rPr")
            else:
                parts.append(child.tag)
    return bool(parts) and all(tag in GRAPHIC_TAGS for tag in parts)


def paragraph_text(paragraph, source=None, issues=None):
    """Read stored Word display text, including cached fields and inline controls."""
    from docx.text.run import Run

    def parts(container):
        for node in container:
            if node.tag == W + "r":
                yield Run(node, paragraph).text
            elif node.tag in {W + "hyperlink", W + "fldSimple"}:
                yield from parts(node)
            elif node.tag == W + "sdt":
                content = node.find(W + "sdtContent")
                if content is not None:
                    yield from parts(content)
                elif issues is not None:
                    issues.append(Issue("docx_inline_element", "Word inline control has no content container.",
                                        location={**source, **xml_location(node)}))
            elif (issues is not None and isinstance(node.tag, str)
                  and node.tag not in NON_TEXT_INLINE and not _drawing_alternatives(node)):
                issues.append(Issue("docx_inline_element", "Word paragraph has an unsupported inline element.",
                                    location={**source, **xml_location(node)}))

    return "".join(parts(paragraph._p))


def inside_object(node):
    return any(parent.tag == W + "object" for parent in node.iterancestors())


def _relationship_id(node):
    value = node.get(REL + "embed") or node.get(REL + "id") or node.get(REL + "link")
    return value if value and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}", value) else None


def _identifier(value):
    return value if value and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", value) else None


def _preview(part, relation_id):
    from PIL import Image

    relation = part.rels.get(relation_id)
    if relation is None:
        return "missing_relationship", None
    if relation.is_external:
        return "external_relationship", None
    if not relation.reltype.endswith("/image"):
        return "not_an_image", None
    target = relation.target_part
    if target.content_type not in {"image/png", "image/jpeg", "image/gif", "image/tiff", "image/bmp", "image/webp"}:
        return "unsupported_format", None
    data = target.blob
    if len(data) > 30_000_000:
        return "size_limit", None
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "GIF", "TIFF", "BMP", "WEBP")) as image:
            if image.width * image.height > 24_000_000:
                return "size_limit", None
    except (OSError, ValueError, Image.DecompressionBombError):
        return "unsupported_format", None
    return "available", data


def read_objects(element, part, source, headings, issues, images, context, *, policy, extract):
    for index, wrapper in enumerate(
        (node for node in element.iter() if node.tag in OLE_TAGS and not inside_object(node)), 1
    ):
        objects = list(wrapper.iter(OLE)) or [wrapper]
        preview_ids = dict.fromkeys(_relationship_id(node) for node in wrapper.iter()
                                    if node.tag in {VML_IMAGE, BLIP})
        location = {**source, "embedded_object": index}
        previews = []
        for preview_number, relation_id in enumerate(preview_ids, 1):
            status, data = _preview(part, relation_id)
            previews.append({"relationship_id": relation_id, "status": status})
            if status == "available" and images is not None:
                images.append(ImageAsset(data if extract else None, {**location, "preview": preview_number},
                                         headings, context, relation_id))
            elif status != "available":
                issues.append(Issue("docx_embedded_preview_unavailable", "Word object preview could not be read locally.",
                                    "warning", {**location, "relationship_id": relation_id, "preview_status": status}))
        issues.append(Issue("docx_unsupported_content", "Word block contains embedded object. Native object was not parsed.",
                            "error" if policy == "strict" else "warning", {
                                **location, **xml_location(wrapper), "heading_path": list(headings),
                                "has_preview": bool(previews), "previews": previews,
                                "objects": [{"prog_id": _identifier(node.get("ProgID")),
                                             "object_type": _identifier(node.get("Type")),
                                             "relationship_id": _relationship_id(node),
                                             **xml_location(node)} for node in objects],
                            }))
