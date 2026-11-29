"""
Pure policy for serving an uploaded invoice file back to a browser.

The review desk shows the original document next to the extracted fields, so the API has to hand the
stored bytes back. Uploaded files are untrusted: a file that claims to be text/html or image/svg+xml
must never be rendered by the browser in the app's own origin. So only a short allow-list of types is
served inline; everything else is forced to download as an opaque blob.

No FastAPI / DB imports, so it is trivially unit-testable.
"""

import re

# what the pipeline accepts at upload (PDF, PNG, JPEG): the only types worth rendering inline
INLINE_TYPES = {"application/pdf", "image/png", "image/jpeg"}


def _clean_filename(name) -> str:
    """Header-safe: keep letters, digits, dot, dash, underscore; no quotes, slashes or line breaks."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", str(name or "invoice"))
    return cleaned.strip(".") or "invoice"


def serve_headers(content_type, filename) -> tuple[str, dict]:
    """-> (media_type, extra response headers) for returning a stored invoice file."""
    ct = str(content_type or "").split(";")[0].strip().lower()
    if ct == "image/jpg":
        ct = "image/jpeg"
    if ct in INLINE_TYPES:
        media, disposition = ct, "inline"
    else:
        media, disposition = "application/octet-stream", "attachment"
    return media, {
        "Content-Disposition": f'{disposition}; filename="{_clean_filename(filename)}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }
