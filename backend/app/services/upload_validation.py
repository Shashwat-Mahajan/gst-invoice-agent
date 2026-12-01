"""
backend/app/services/upload_validation.py

Pure checks for an uploaded invoice file. No database, no framework, so it is
unit-tested directly.

The browser's Content-Type header is just a claim, so the file's own first
bytes decide what it is. The detected type is what gets stored.

Not covered here (listed in the roadmap): malware scanning, proof that a PDF
is well formed, decompression-bomb limits for very large images, and a limit
on the request body before it reaches the app (that belongs in the reverse
proxy once the app is hosted).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# One invoice file. Phone photos are ~2-10 MB; 15 MB leaves room for a
# multi-page scan without letting one request tie up the OCR worker.
MAX_UPLOAD_BYTES = 15 * 1024 * 1024

_MAX_NAME = 150


@dataclass(frozen=True)
class UploadCheck:
    content_type: Optional[str]
    status_code: Optional[int]  # None = accepted
    detail: Optional[str]


def sniff_content_type(data: bytes) -> Optional[str]:
    """'application/pdf', 'image/png', 'image/jpeg', or None if it is none of them."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    # The PDF spec tolerates a few stray bytes before the header.
    if b"%PDF-" in data[:1024]:
        return "application/pdf"
    return None


def check_upload(data: bytes) -> UploadCheck:
    """Validate the bytes read from an upload (read at most MAX_UPLOAD_BYTES + 1)."""
    if len(data) > MAX_UPLOAD_BYTES:
        mb = MAX_UPLOAD_BYTES // (1024 * 1024)
        return UploadCheck(None, 413, f"The file is larger than {mb} MB.")
    if not data:
        return UploadCheck(None, 400, "The uploaded file is empty.")
    content_type = sniff_content_type(data)
    if content_type is None:
        return UploadCheck(
            None,
            400,
            "Unsupported file: the content is not a PDF, PNG or JPEG.",
        )
    return UploadCheck(content_type, None, None)


def safe_filename(name: Optional[str], fallback: str = "upload") -> str:
    """Keep only the file's own name: no folders, no control or reserved characters,
    bounded length with the extension preserved."""
    base = (name or "").replace("\\", "/").split("/")[-1]
    base = "".join(ch for ch in base if ch.isprintable() and ch not in '<>:"|?*')
    base = base.strip(" .")
    if not base:
        return fallback
    if len(base) > _MAX_NAME:
        stem, dot, ext = base.rpartition(".")
        if dot and 0 < len(ext) <= 10:
            base = stem[: _MAX_NAME - len(ext) - 1] + "." + ext
        else:
            base = base[:_MAX_NAME]
    return base
