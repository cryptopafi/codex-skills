#!/usr/bin/env python3
"""Deterministic QA checks for raster banner exports."""

from __future__ import annotations

import argparse
import csv
from difflib import SequenceMatcher
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageEnhance, ImageOps, ImageStat


PRESETS = {
    "smsplus-800w": {"width": 800, "height": 419, "format": "jpg", "max_kb": 300},
    "smsplus-min": {"width": 600, "height": 315, "format": "jpg", "max_kb": 300},
    "push-1440x720": {"width": 1440, "height": 720, "format": "jpg", "max_kb": 150},
    "rcs-square": {"width": 1080, "height": 1080, "format": "jpg", "max_kb": 100},
    "rcs-4x3": {"width": 1440, "height": 1080, "format": "jpg", "max_kb": 100},
    "whatsapp-header": {"width": 800, "height": 450, "format": "jpg", "max_kb": 200},
    "whatsapp-status": {"width": 1080, "height": 1920, "format": "jpg", "max_kb": 300},
    "inapp-interstitial": {"width": 1080, "height": 1920, "format": "jpg", "max_kb": 300},
    "iab-300x250": {"width": 300, "height": 250, "format": "jpg", "max_kb": 150},
    "iab-250x250": {"width": 250, "height": 250, "format": "jpg", "max_kb": 150},
    "iab-320x50": {"width": 320, "height": 50, "format": "jpg", "max_kb": 150},
    "iab-320x100": {"width": 320, "height": 100, "format": "jpg", "max_kb": 150},
}


FORMAT_ALIASES = {
    "jpeg": "jpg",
    "jpg": "jpg",
    "png": "png",
    "gif": "gif",
    "webp": "webp",
}


@dataclass
class Issue:
    severity: str
    code: str
    message: str


@dataclass
class OcrWord:
    text: str
    conf: float
    left: int
    top: int
    width: int
    height: int


def normalize_format(value: str | None) -> str | None:
    if value is None:
        return None
    return FORMAT_ALIASES.get(value.strip().lower(), value.strip().lower())


def normalize_text(value: str) -> str:
    value = value.lower()
    value = value.replace("$", " dollar ")
    value = value.replace("€", " euro ")
    value = value.replace("£", " pound ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def compact_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", normalize_text(value))


def token_coverage(expected: str, observed: str) -> float:
    expected_tokens = [t for t in normalize_text(expected).split() if t]
    observed_normalized = normalize_text(observed)
    observed_tokens = set(observed_normalized.split())
    observed_token_list = list(observed_tokens)
    observed_compact = compact_text(observed)
    if not expected_tokens:
        return 1.0
    def token_matched(token: str) -> bool:
        if token in observed_tokens or token in observed_compact:
            return True
        if len(token) < 4:
            return False
        return any(
            abs(len(token) - len(observed_token)) <= 2
            and SequenceMatcher(None, token, observed_token).ratio() >= 0.72
            for observed_token in observed_token_list
            if len(observed_token) >= 4
        )

    hits = sum(1 for token in expected_tokens if token_matched(token))
    return hits / len(expected_tokens)


def expected_text_matched(expected: str, observed: str) -> tuple[float, bool]:
    coverage = token_coverage(expected, observed)
    expected_normalized = normalize_text(expected)
    observed_normalized = normalize_text(observed)
    expected_compact = compact_text(expected)
    observed_compact = compact_text(observed)
    matched = (
        bool(expected_normalized and expected_normalized in observed_normalized)
        or bool(expected_compact and expected_compact in observed_compact)
        or coverage >= 0.72
    )
    return coverage, matched


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="QA raster banner export.")
    parser.add_argument("--image", required=True, help="Banner image path.")
    parser.add_argument("--channel-preset", choices=sorted(PRESETS), help="Known channel preset.")
    parser.add_argument("--width", type=int, help="Expected width in px.")
    parser.add_argument("--height", type=int, help="Expected height in px.")
    parser.add_argument("--max-kb", type=float, help="Maximum file size in KB.")
    parser.add_argument("--format", dest="expected_format", help="Expected format: jpg, png, gif, webp.")
    parser.add_argument("--expected-text", action="append", default=[], help="Visible text expected in OCR output. Repeatable.")
    parser.add_argument("--required-disclaimer", action="append", default=[], help="Disclaimer text expected in OCR output. Repeatable.")
    parser.add_argument("--report", help="Markdown report path. Defaults next to image.")
    parser.add_argument("--json-report", help="JSON report path. Defaults next to image.")
    parser.add_argument("--min-edge-margin-px", type=int, default=None, help="Minimum OCR word distance from image edge.")
    parser.add_argument("--ocr-lang", default="eng+fra", help="Tesseract language string.")
    parser.add_argument("--visual-confirmed", action="store_true", help="Record that manual visual inspection was completed.")
    return parser.parse_args()


def apply_preset(args: argparse.Namespace) -> dict:
    expected = {}
    if args.channel_preset:
        expected.update(PRESETS[args.channel_preset])
    if args.width is not None:
        expected["width"] = args.width
    if args.height is not None:
        expected["height"] = args.height
    if args.max_kb is not None:
        expected["max_kb"] = args.max_kb
    if args.expected_format is not None:
        expected["format"] = normalize_format(args.expected_format)
    return expected


def build_ocr_sources(image_path: Path, tmp_dir: Path) -> list[Path]:
    sources = [image_path]
    try:
        with Image.open(image_path) as source:
            image = source.convert("RGB")
            width, height = image.size
            boxes = [
                ("full", (0, 0, width, height)),
                ("left", (0, 0, max(1, round(width * 0.48)), height)),
                ("right", (min(width - 1, round(width * 0.52)), 0, width, height)),
                ("center", (max(0, round(width * 0.30)), 0, min(width, round(width * 0.70)), height)),
                ("lower_left", (0, max(0, round(height * 0.45)), max(1, round(width * 0.48)), height)),
                ("lower_right", (min(width - 1, round(width * 0.52)), max(0, round(height * 0.45)), width, height)),
                ("left_panel", (max(0, round(width * 0.07)), max(0, round(height * 0.37)), min(width, round(width * 0.34)), min(height, round(height * 0.75)))),
                ("left_offer_line", (max(0, round(width * 0.07)), max(0, round(height * 0.57)), min(width, round(width * 0.34)), min(height, round(height * 0.68)))),
                ("left_offer_line_tight", (max(0, round(width * 0.09)), max(0, round(height * 0.585)), min(width, round(width * 0.31)), min(height, round(height * 0.65)))),
                ("left_cta", (max(0, round(width * 0.16)), max(0, round(height * 0.63)), min(width, round(width * 0.33)), min(height, round(height * 0.72)))),
                ("right_panel", (max(0, round(width * 0.67)), max(0, round(height * 0.37)), min(width, round(width * 0.99)), min(height, round(height * 0.75)))),
            ]
            for name, box in boxes:
                crop = image.crop(box)
                gray = ImageOps.grayscale(crop)
                gray = ImageOps.autocontrast(gray)
                gray = ImageEnhance.Contrast(gray).enhance(2.2)
                scale = 3
                resized = gray.resize((gray.width * scale, gray.height * scale), Image.Resampling.LANCZOS)
                out_path = tmp_dir / f"ocr_{name}.png"
                resized.save(out_path)
                sources.append(out_path)
    except Exception:
        return sources
    return sources


def run_tesseract_text(image_path: Path, lang: str, psm: str) -> tuple[str, Issue | None]:
    text_cmd = ["tesseract", str(image_path), "stdout", "-l", lang, "--psm", psm]
    try:
        text_proc = subprocess.run(text_cmd, check=False, text=True, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        return "", Issue("warn", "OCR_TIMEOUT", f"tesseract exceeded 30 second timeout on {image_path.name} psm {psm}.")
    if text_proc.returncode != 0:
        return "", Issue("warn", "OCR_TEXT_FAILED", text_proc.stderr.strip() or f"tesseract text extraction failed on {image_path.name} psm {psm}.")
    return text_proc.stdout.strip(), None


def run_tesseract(image_path: Path, lang: str) -> tuple[str, list[OcrWord], list[Issue]]:
    issues: list[Issue] = []
    if shutil.which("tesseract") is None:
        issues.append(Issue("warn", "OCR_UNAVAILABLE", "tesseract CLI not found; expected-copy checks require manual review."))
        return "", [], issues

    with tempfile.TemporaryDirectory(prefix="banner-qa-") as tmp:
        tmp_dir = Path(tmp)
        base = Path(tmp) / "ocr"
        tsv_cmd = ["tesseract", str(image_path), str(base), "-l", lang, "--psm", "6", "tsv"]
        try:
            text_parts: list[str] = []
            seen_texts: set[str] = set()
            for source_path in build_ocr_sources(image_path, tmp_dir):
                for psm in ("6", "7", "11"):
                    text, text_issue = run_tesseract_text(source_path, lang, psm)
                    if text_issue:
                        if source_path == image_path:
                            issues.append(text_issue)
                        continue
                    normalized = normalize_text(text)
                    if normalized and normalized not in seen_texts:
                        seen_texts.add(normalized)
                        text_parts.append(text)
            text = "\n".join(text_parts)

            tsv_proc = subprocess.run(tsv_cmd, check=False, text=True, capture_output=True, timeout=30)
            words: list[OcrWord] = []
            tsv_path = base.with_suffix(".tsv")
            if tsv_proc.returncode == 0 and tsv_path.exists():
                with tsv_path.open(newline="", encoding="utf-8", errors="replace") as handle:
                    for row in csv.DictReader(handle, delimiter="\t"):
                        raw = (row.get("text") or "").strip()
                        if not raw:
                            continue
                        try:
                            conf = float(row.get("conf") or -1)
                            if conf < 0:
                                continue
                            words.append(
                                OcrWord(
                                    text=raw,
                                    conf=conf,
                                    left=int(float(row.get("left") or 0)),
                                    top=int(float(row.get("top") or 0)),
                                    width=int(float(row.get("width") or 0)),
                                    height=int(float(row.get("height") or 0)),
                                )
                            )
                        except ValueError:
                            continue
            else:
                issues.append(Issue("warn", "OCR_BOXES_FAILED", tsv_proc.stderr.strip() or "tesseract TSV extraction failed."))
            return text, words, issues
        except subprocess.TimeoutExpired:
            return "", [], [Issue("warn", "OCR_TIMEOUT", "tesseract exceeded 30 second timeout; manual text review required.")]


def image_format(image: Image.Image, path: Path) -> str:
    fmt = normalize_format(image.format or path.suffix.lstrip("."))
    return fmt or "unknown"


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    channels = []
    for value in rgb:
        c = value / 255
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    l1 = relative_luminance(a)
    l2 = relative_luminance(b)
    high, low = max(l1, l2), min(l1, l2)
    return (high + 0.05) / (low + 0.05)


def quantile(values: list[float], q: float) -> float:
    if not values:
        return 0
    values = sorted(values)
    pos = (len(values) - 1) * q
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return values[low]
    return values[low] * (high - pos) + values[high] * (pos - low)


def crop_contrast_risk(image: Image.Image, words: Iterable[OcrWord]) -> list[Issue]:
    issues: list[Issue] = []
    rgb = image.convert("RGB")
    for word in words:
        if len(word.text.strip()) < 2 or word.conf < 45:
            continue
        pad = 2
        left = max(0, word.left - pad)
        top = max(0, word.top - pad)
        right = min(rgb.width, word.left + word.width + pad)
        bottom = min(rgb.height, word.top + word.height + pad)
        if right <= left or bottom <= top:
            continue
        crop = rgb.crop((left, top, right, bottom))
        get_flattened_data = getattr(crop, "get_flattened_data", None)
        pixels = list(get_flattened_data() if get_flattened_data else crop.getdata())
        if len(pixels) < 8:
            continue
        lum = [relative_luminance(pixel) for pixel in pixels]
        lo = quantile(lum, 0.1)
        hi = quantile(lum, 0.9)
        low_rgb = tuple(int(x * 255) for x in (lo, lo, lo))
        high_rgb = tuple(int(x * 255) for x in (hi, hi, hi))
        if contrast_ratio(low_rgb, high_rgb) < 2.2:
            issues.append(Issue("warn", "LOW_CONTRAST_RISK", f"OCR word '{word.text}' has low local contrast risk."))
            if len(issues) >= 5:
                break
    return issues


def build_report(data: dict) -> str:
    issue_lines = []
    for issue in data["issues"]:
        issue_lines.append(f"- **{issue['severity'].upper()} {issue['code']}**: {issue['message']}")
    if not issue_lines:
        issue_lines.append("- None detected by automated checks.")

    expected_lines = []
    for item in data["expected_text_checks"]:
        expected_lines.append(
            f"- `{item['text']}`: coverage={item['coverage']:.2f}, matched={str(item['matched']).lower()}"
        )
    if not expected_lines:
        expected_lines.append("- No expected text provided.")

    return "\n".join(
        [
            f"# Banner Visual QA - {data['status']}",
            "",
            f"- Image: `{data['image']}`",
            f"- Checked at: `{data['checked_at']}`",
            f"- Dimensions: `{data['actual']['width']}x{data['actual']['height']}`",
            f"- Format: `{data['actual']['format']}`",
            f"- File size: `{data['actual']['file_kb']:.1f} KB`",
            f"- OCR available: `{str(data['ocr']['available']).lower()}`",
            f"- Visual inspection confirmed: `{str(data['visual_confirmed']).lower()}`",
            "",
            "## Expected",
            "",
            f"- Dimensions: `{data['expected'].get('width', 'unspecified')}x{data['expected'].get('height', 'unspecified')}`",
            f"- Format: `{data['expected'].get('format', 'unspecified')}`",
            f"- Max KB: `{data['expected'].get('max_kb', 'unspecified')}`",
            "",
            "## Expected Text Checks",
            "",
            *expected_lines,
            "",
            "## Issues",
            "",
            *issue_lines,
            "",
            "## OCR Text",
            "",
            "```text",
            data["ocr"]["text"] or "",
            "```",
            "",
            "## Manual Gate",
            "",
            "Automated QA is not a final design approval. Open the final image at 100% and verify text formatting, hierarchy, clipping, brand fit, and professional polish before delivery.",
            "",
        ]
    )


def main() -> int:
    args = parse_args()
    image_path = Path(args.image).expanduser().resolve()
    issues: list[Issue] = []
    if not image_path.exists():
        print(f"Image not found: {image_path}", file=sys.stderr)
        return 2

    expected = apply_preset(args)
    report_path = Path(args.report).expanduser().resolve() if args.report else image_path.with_suffix(image_path.suffix + ".qa.md")
    json_report_path = Path(args.json_report).expanduser().resolve() if args.json_report else image_path.with_suffix(image_path.suffix + ".qa.json")

    try:
        with Image.open(image_path) as img:
            image = img.copy()
            actual = {
                "width": image.width,
                "height": image.height,
                "format": image_format(img, image_path),
                "file_kb": image_path.stat().st_size / 1024,
            }
    except Exception as exc:
        print(f"Could not read image: {exc}", file=sys.stderr)
        return 2

    if "width" in expected and actual["width"] != expected["width"]:
        issues.append(Issue("fail", "WIDTH_MISMATCH", f"Expected width {expected['width']}px, got {actual['width']}px."))
    if "height" in expected and actual["height"] != expected["height"]:
        issues.append(Issue("fail", "HEIGHT_MISMATCH", f"Expected height {expected['height']}px, got {actual['height']}px."))
    if "format" in expected and actual["format"] != expected["format"]:
        issues.append(Issue("fail", "FORMAT_MISMATCH", f"Expected format {expected['format']}, got {actual['format']}."))
    if "max_kb" in expected and actual["file_kb"] > expected["max_kb"]:
        issues.append(Issue("fail", "FILE_TOO_LARGE", f"Expected <= {expected['max_kb']} KB, got {actual['file_kb']:.1f} KB."))

    stat = ImageStat.Stat(image.convert("L"))
    if stat.stddev[0] < 3:
        issues.append(Issue("fail", "NEAR_BLANK_IMAGE", f"Image luminance stddev is {stat.stddev[0]:.2f}; export may be blank or nearly blank."))

    ocr_text, ocr_words, ocr_issues = run_tesseract(image_path, args.ocr_lang)
    issues.extend(ocr_issues)
    ocr_available = bool(ocr_text or ocr_words)

    expected_text = list(args.expected_text) + list(args.required_disclaimer)
    expected_checks = []
    if expected_text and not ocr_available:
        issues.append(Issue("warn", "EXPECTED_TEXT_MANUAL_REVIEW", "Expected text was provided but OCR did not return usable text."))
    for text in expected_text:
        coverage, matched = expected_text_matched(text, ocr_text)
        expected_checks.append({"text": text, "coverage": coverage, "matched": matched})
        if ocr_available and not matched:
            issues.append(Issue("fail", "EXPECTED_TEXT_MISSING", f"Expected visible text not found by OCR: {text!r} (coverage {coverage:.2f})."))

    edge_margin = args.min_edge_margin_px
    if edge_margin is None:
        edge_margin = max(6, round(min(actual["width"], actual["height"]) * 0.035))
    edge_risks = []
    for word in ocr_words:
        if word.conf < 45 or len(word.text.strip()) < 2:
            continue
        right = word.left + word.width
        bottom = word.top + word.height
        if word.left < edge_margin or word.top < edge_margin or actual["width"] - right < edge_margin or actual["height"] - bottom < edge_margin:
            edge_risks.append(word.text)
    if edge_risks:
        preview = ", ".join(edge_risks[:8])
        issues.append(Issue("warn", "TEXT_EDGE_RISK", f"OCR text appears within {edge_margin}px of an edge: {preview}."))

    issues.extend(crop_contrast_risk(image, ocr_words))

    if not args.visual_confirmed:
        issues.append(Issue("warn", "VISUAL_GATE_REQUIRED", "Manual visual inspection has not been recorded."))

    has_fail = any(issue.severity == "fail" for issue in issues)
    has_warn = any(issue.severity == "warn" for issue in issues)
    status = "FAIL" if has_fail else "REVIEWABLE_PASS" if has_warn else "PASS"

    data = {
        "status": status,
        "image": str(image_path),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "expected": expected,
        "actual": actual,
        "ocr": {
            "available": ocr_available,
            "word_count": len(ocr_words),
            "text": ocr_text,
        },
        "expected_text_checks": expected_checks,
        "visual_confirmed": args.visual_confirmed,
        "issues": [asdict(issue) for issue in issues],
    }

    report_path.parent.mkdir(parents=True, exist_ok=True)
    json_report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(build_report(data), encoding="utf-8")
    json_report_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{status}: {report_path}")
    print(f"JSON: {json_report_path}")
    return 1 if has_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
