"""Selective image processing, per-image cache and publication review."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import math
from pathlib import Path
import re
from threading import Lock
from time import monotonic, sleep

from . import publish
from .models import ImageAsset, Issue, ParsedBlock, SourceFile
from .parsers import build_ocr
from .vision import LIST_FIELDS, PROMPT_VERSION, VisionClient, VisionFailure, validate_result


def _options(defaults, value, label):
    if not isinstance(value, dict) or set(value) - set(defaults):
        raise ValueError(f"invalid multimodal.{label} options")
    return {**defaults, **value}


def load_multimodal(raw: dict) -> dict:
    options = _options({
        "enabled": False, "mode": "strict", "extract_images": True, "cache_enabled": True,
        "max_images_per_run": 100, "max_image_dimension": 1600, "pdf_resolution": 150,
        "failure_policy": "warning", "ocr": {}, "vlm": {}, "auto": {}, "review": {},
    }, raw, "root")
    for name in ("ocr", "vlm", "auto", "review"):
        if not isinstance(options[name], dict):
            raise ValueError(f"multimodal.{name} must be a table")
    options["ocr"] = _options({
        "enabled": False, "engine": "tesseract", "language": "chi_sim+eng",
        "binary": "tesseract", "timeout": 90, "version": "", "minimum_confidence": 0.85,
    }, options["ocr"], "ocr")
    options["vlm"] = _options({
        "enabled": False, "provider": "openai_compatible", "endpoint_scope": "external",
        "timeout": 60, "max_retries": 2, "concurrency": 2, "model_version": "",
    }, options["vlm"], "vlm")
    options["auto"] = _options({"min_ocr_chars": 30, "vlm_fallback": False, "diagram_min_aspect_ratio": 0.0}, options["auto"], "auto")
    options["review"] = _options({"approved": {}}, options["review"], "review")
    if options["mode"] not in {"strict", "warn", "ocr", "vlm", "auto"}:
        raise ValueError("invalid multimodal.mode")
    if options["failure_policy"] not in {"warning", "error"}:
        raise ValueError("invalid multimodal.failure_policy")
    if options["vlm"]["provider"] != "openai_compatible" or options["vlm"]["endpoint_scope"] not in {
        "local", "internal", "external"
    }:
        raise ValueError("invalid VLM provider or endpoint scope")
    for value in (options["enabled"], options["extract_images"], options["cache_enabled"],
                  options["ocr"]["enabled"], options["vlm"]["enabled"], options["auto"]["vlm_fallback"]):
        if type(value) is not bool:
            raise ValueError("multimodal switches must be booleans")
    for value, minimum, maximum in (
        (options["max_images_per_run"], 0, 10000), (options["max_image_dimension"], 32, 4096),
        (options["pdf_resolution"], 36, 300), (options["ocr"]["timeout"], 1, 600),
        (options["vlm"]["timeout"], 1, 600), (options["vlm"]["concurrency"], 1, 16),
        (options["vlm"]["max_retries"], 0, 5), (options["auto"]["min_ocr_chars"], 1, 5000),
    ):
        if type(value) is not int or not minimum <= value <= maximum:
            raise ValueError("multimodal numeric option is outside the supported range")
    aspect = options["auto"]["diagram_min_aspect_ratio"]
    if type(aspect) not in {int, float} or not 0 <= aspect <= 20:
        raise ValueError("invalid multimodal.auto.diagram_min_aspect_ratio")
    confidence = options["ocr"]["minimum_confidence"]
    if type(confidence) not in {int, float} or not 0 <= confidence <= 1:
        raise ValueError("invalid multimodal.ocr.minimum_confidence")
    for name in ("engine", "language", "binary", "version"):
        if not isinstance(options["ocr"][name], str) or name != "version" and not options["ocr"][name]:
            raise ValueError("invalid multimodal OCR setting")
    if options["ocr"]["engine"] != "tesseract" or not isinstance(options["vlm"]["model_version"], str):
        raise ValueError("invalid multimodal engine or model version")
    approved = options["review"]["approved"]
    if not isinstance(approved, dict) or any(
        not re.fullmatch(r"IMG_[0-9a-f]{64}", key) or not isinstance(value, str)
        or not publish.DIGEST_RE.fullmatch(value) for key, value in approved.items()
    ):
        raise ValueError("multimodal.review.approved must map image IDs to review digests")
    return options


def _hash(value) -> str:
    return publish.digest(publish.canonical_json(value))


def _png(raw: bytes, maximum: int) -> tuple[bytes, float]:
    from PIL import Image

    with Image.open(BytesIO(raw)) as image:
        if image.width * image.height > 24_000_000:
            raise ValueError("image exceeds pixel limit")
        aspect = image.width / image.height
        image.thumbnail((maximum, maximum))
        rgb = image.convert("RGBA")
        canvas = Image.new("RGB", rgb.size, "white")
        canvas.paste(rgb, mask=rgb.getchannel("A"))
        buffer = BytesIO()
        canvas.save(buffer, format="PNG")
        return buffer.getvalue(), aspect


class ImageProcessor:
    def __init__(self, options: dict, root: Path):
        self.options = options
        self.root = root
        self.active = options["enabled"]
        self.mode = options["mode"]
        ocr = options["ocr"]
        self.ocr = build_ocr({key: ocr[key] for key in ("engine", "language", "binary", "timeout")}) if (
            self.active and self.mode in {"ocr", "auto"} and ocr["enabled"]
        ) else None
        vlm = options["vlm"]
        self.vision = VisionClient.from_environment(vlm) if (
            self.active and self.mode in {"vlm", "auto"} and vlm["enabled"]
            and (self.mode == "vlm" or options["auto"]["vlm_fallback"])
        ) else None
        self.stats = {"api_calls": 0, "token_total": 0, "api_calls_without_token_usage": 0,
                      "api_seconds": 0.0, "image_cache_hits": 0, "processed_images": 0,
                      "ocr_attempts": 0}
        self.lock = Lock()
        self.cache_locks = [Lock() for _ in range(32)]
        backend = None if self.vision is None else {
            "endpoint": self.vision.endpoint, "model": self.vision.model, "scope": self.vision.scope,
        }
        self.policy = _hash([options, backend, PROMPT_VERSION])
        self.backend = backend

    @property
    def collect_images(self):
        return self.active

    def _cache(self, method, image_hash, context, recognize):
        codec = self.options["ocr"] if method == "ocr" else [self.backend, self.options["vlm"]["model_version"], PROMPT_VERSION]
        key = _hash([method, image_hash, codec, context, self.options["max_image_dimension"]])
        guard = self.cache_locks[int(key[:2], 16) % len(self.cache_locks)]
        with guard:
            cache = self.root / "multimodal"
            if self.options["cache_enabled"]:
                cached = publish.read_cached(cache, key, required=("result",))
                if cached:
                    try:
                        result = validate_result(cached["result"])
                    except (KeyError, ValueError):
                        pass
                    else:
                        with self.lock:
                            self.stats["image_cache_hits"] += 1
                        return result, True
            with self.lock:
                if self.stats["processed_images"] >= self.options["max_images_per_run"]:
                    raise VisionFailure("IMAGE_LIMIT")
                self.stats["processed_images"] += 1
            result = validate_result(recognize())
            if self.options["cache_enabled"]:
                publish.write_cached(cache, key, {"result": result})
            return result, False

    def _ocr_result(self, png):
        with self.lock:
            self.stats["ocr_attempts"] += 1
        try:
            result = self.ocr.recognize_png(png)
            if (
                not isinstance(result.text, str) or not result.text.strip()
                or result.confidence is None or not math.isfinite(result.confidence)
                or not self.options["ocr"]["minimum_confidence"] <= result.confidence <= 1
            ):
                raise ValueError
        except Exception:
            raise VisionFailure("IMAGE_OCR_UNRELIABLE") from None
        return {"image_type": "scanned_text", "title": "", "original_text": result.text,
                "description": "", **{key: [] for key in LIST_FIELDS}, "needs_review": True}

    def _vision_result(self, png, context):
        for attempt in range(self.options["vlm"]["max_retries"] + 1):
            with self.lock:
                # Counting wire attempts separately bounds retries as well.
                if self.stats["api_calls"] >= self.options["max_images_per_run"]:
                    raise VisionFailure("IMAGE_API_LIMIT")
                self.stats["api_calls"] += 1
            started = monotonic()
            tokens = None
            try:
                result, tokens = self.vision.recognize(png, context)
                return validate_result(result)
            except VisionFailure as error:
                if not error.retryable or attempt == self.options["vlm"]["max_retries"]:
                    raise
            finally:
                with self.lock:
                    self.stats["api_seconds"] += monotonic() - started
                    if type(tokens) is int and tokens >= 0:
                        self.stats["token_total"] += tokens
                    else:
                        self.stats["api_calls_without_token_usage"] += 1
            sleep(min(2 ** attempt, 4))
        raise RuntimeError("unreachable VLM retry state")

    def _recognize(self, source, asset, image_hash):
        if self.mode in {"strict", "warn"} or not self.options["extract_images"]:
            raise VisionFailure("IMAGE_NOT_PROCESSED")
        if asset.data is None:
            raise VisionFailure("IMAGE_UNSUPPORTED_DRAWING")
        try:
            png, aspect = _png(asset.data, self.options["max_image_dimension"])
        except Exception:
            raise VisionFailure("IMAGE_UNSUPPORTED_FORMAT") from None

        ocr_failure = None
        auto = self.options["auto"]
        diagram_hint = (
            self.mode == "auto" and auto["vlm_fallback"]
            and auto["diagram_min_aspect_ratio"] > 0 and aspect >= auto["diagram_min_aspect_ratio"]
        )
        if self.ocr is not None and not diagram_hint:
            try:
                result, hit = self._cache("ocr", image_hash, (), lambda: self._ocr_result(png))
                short_ocr = len(result["original_text"].strip()) < self.options["auto"]["min_ocr_chars"]
                if self.mode == "ocr" or not short_ocr or not self.options["auto"]["vlm_fallback"]:
                    return result, hit, "ocr"
                ocr_failure = VisionFailure("IMAGE_AUTO_REVIEW_REQUIRED")
            except VisionFailure as error:
                ocr_failure = error
        if self.mode == "vlm" or self.mode == "auto" and self.options["auto"]["vlm_fallback"]:
            if self.vision is None:
                raise VisionFailure("IMAGE_VLM_NOT_CONFIGURED")
            # Check for every occurrence, before cache or request. Internal
            # endpoints also receive data off this host and require consent.
            if self.vision.scope != "local" and source.metadata.get("external_api_approved") is not True:
                raise VisionFailure("IMAGE_EXTERNAL_NOT_APPROVED")
            context = tuple(part for part in (*asset.heading_path, *asset.context) if part)[:8]
            result, hit = self._cache("vlm", image_hash, context, lambda: self._vision_result(png, context))
            return result, hit, "vlm"
        raise ocr_failure or VisionFailure("IMAGE_OCR_NOT_CONFIGURED")

    def _describe(self, source: SourceFile, asset: ImageAsset):
        image_hash = publish.digest(asset.data) if asset.data is not None else None
        image_id = "IMG_" + _hash([source.doc_id, asset.source, image_hash, asset.origin])
        location = {**asset.source, "image_id": image_id}
        entry = {"image_id": image_id, "image_hash": image_hash, "source": location,
                 "heading_path": list(asset.heading_path), "review_status": "unprocessed"}
        return entry

    def describe(self, source: SourceFile, assets: list[ImageAsset]):
        return [self._describe(source, asset) for asset in assets]

    def _one(self, source: SourceFile, asset: ImageAsset):
        entry = self._describe(source, asset)
        image_id, image_hash, location = entry["image_id"], entry["image_hash"], entry["source"]
        try:
            result, cached, method = self._recognize(source, asset, image_hash)
        except (VisionFailure, ValueError, OSError) as error:
            code = str(error) if isinstance(error, VisionFailure) else "IMAGE_PROCESSING_FAILED"
            severity = {"strict": "error", "warn": "warning"}.get(self.mode, self.options["failure_policy"])
            if "embedded_object" in asset.source:
                severity = "warning"
            if asset.data is None and self.options["extract_images"]:
                code = "IMAGE_UNSUPPORTED_DRAWING"
            return None, entry, Issue(code, "Image content was not ingested.", severity, location)

        model = self.vision.model if method == "vlm" else None
        review = _hash([source.doc_id, source.file_hash, image_id, result, method,
                        [self.backend, self.options["vlm"]["model_version"]] if method == "vlm" else self.options["ocr"],
                        self.options["max_image_dimension"], PROMPT_VERSION])
        approved = self.options["review"]["approved"].get(image_id) == review
        info = {**entry, "image_type": result["image_type"], "extraction_method": method,
                "model_name": model, "prompt_version": PROMPT_VERSION if method == "vlm" else None,
                "needs_review": not approved, "review_status": "approved" if approved else "pending",
                "review_digest": review}
        # Keep potentially restricted output out of the report and out of
        # unreviewed parents, children and their document-level cache payloads.
        review_dir = self.root / "multimodal" / "review"
        publish.write_json(review_dir / f"{review}.json", {**info, "result": result,
                                                           "source_relpath": source.relative_path,
                                                           "surrounding_text": asset.context})
        entry = {**info, "cache_hit": cached}
        if not approved:
            return None, entry, Issue("IMAGE_REVIEW_REQUIRED", "Image evidence is pending review.", "warning", location)
        lines = [f"图像类型: {result['image_type']}"]
        for field, label in (("title", "标题"), ("original_text", "识别原文"), ("description", "图像描述"),
                             ("entities", "实体"), ("relationships", "关系"), ("parameters", "参数"),
                             ("uncertain_items", "不确定项")):
            value = result[field]
            if value:
                lines.append(f"{label}: " + ("\n".join(value) if isinstance(value, list) else value))
        return ParsedBlock("image", "\n".join(lines), asset.heading_path, (location,), protected=True,
                           image={**info, "source_spans": [location]}), entry, None

    def process(self, source: SourceFile, images: list[ImageAsset]):
        workers = self.options["vlm"]["concurrency"] if self.vision else 1
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(lambda asset: self._one(source, asset), images))
        blocks = [block for block, _, _ in results if block is not None]
        entries = [entry for _, entry, _ in results]
        issues = [issue for _, _, issue in results if issue is not None]
        return blocks, entries, issues
