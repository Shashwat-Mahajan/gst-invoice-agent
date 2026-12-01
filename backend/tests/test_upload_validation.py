from app.services.upload_validation import (
    MAX_UPLOAD_BYTES,
    check_upload,
    safe_filename,
    sniff_content_type,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"rest"
JPG = b"\xff\xd8\xff\xe0" + b"rest"
PDF = b"%PDF-1.4\n" + b"rest"


def test_sniff_known_types():
    assert sniff_content_type(PNG) == "image/png"
    assert sniff_content_type(JPG) == "image/jpeg"
    assert sniff_content_type(PDF) == "application/pdf"


def test_sniff_pdf_with_stray_leading_bytes():
    assert sniff_content_type(b"\n\n%PDF-1.7\n") == "application/pdf"
    assert sniff_content_type(b"\xef\xbb\xbf%PDF-1.7\n") == "application/pdf"


def test_sniff_rejects_other_content():
    assert sniff_content_type(b"<html><body>hi</body></html>") is None
    assert sniff_content_type(b'<svg xmlns="http://www.w3.org/2000/svg"/>') is None
    assert sniff_content_type(b"just some text") is None
    assert sniff_content_type(b"PK\x03\x04zip") is None
    assert sniff_content_type(b"") is None


def test_check_upload_accepts_real_types_and_reports_detected_type():
    for data, ctype in (
        (PDF, "application/pdf"),
        (PNG, "image/png"),
        (JPG, "image/jpeg"),
    ):
        c = check_upload(data)
        assert c.status_code is None and c.content_type == ctype


def test_check_upload_rejects_empty():
    c = check_upload(b"")
    assert c.status_code == 400 and c.content_type is None


def test_check_upload_rejects_unknown_content():
    c = check_upload(b"hello, I am not an invoice")
    assert c.status_code == 400
    assert "PDF, PNG or JPEG" in c.detail


def test_check_upload_rejects_oversized_with_413():
    c = check_upload(PDF + b"x" * MAX_UPLOAD_BYTES)
    assert c.status_code == 413
    assert "15 MB" in c.detail


def test_check_upload_accepts_exactly_the_limit():
    data = (PDF + b"x" * MAX_UPLOAD_BYTES)[:MAX_UPLOAD_BYTES]
    assert len(data) == MAX_UPLOAD_BYTES
    assert check_upload(data).status_code is None


def test_safe_filename_strips_folders():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("C:\\Users\\a\\inv.pdf") == "inv.pdf"
    assert safe_filename("/abs/path/inv.pdf") == "inv.pdf"


def test_safe_filename_removes_unsafe_characters():
    assert safe_filename('inv<>:"|?*.pdf') == "inv.pdf"
    assert safe_filename("inv\x00\n.pdf") == "inv.pdf"
    assert safe_filename("  spaced name .pdf. ") == "spaced name .pdf"


def test_safe_filename_fallback():
    assert safe_filename(None) == "upload"
    assert safe_filename("") == "upload"
    assert safe_filename("   ") == "upload"
    assert safe_filename("..") == "upload"


def test_safe_filename_long_name_keeps_extension():
    out = safe_filename("a" * 300 + ".pdf")
    assert out.endswith(".pdf") and len(out) == 150
    assert len(safe_filename("b" * 300)) == 150


def test_safe_filename_keeps_ordinary_unicode():
    assert safe_filename("résumé 2026.pdf") == "résumé 2026.pdf"
    assert safe_filename("चालान 2026.pdf") == "चालान 2026.pdf"
