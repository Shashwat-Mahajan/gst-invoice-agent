from app.services.file_serving import serve_headers


def test_pdf_png_jpeg_are_served_inline():
    for ct in ("application/pdf", "image/png", "image/jpeg"):
        media, headers = serve_headers(ct, "bill.pdf")
        assert media == ct
        assert headers["Content-Disposition"].startswith("inline;")


def test_jpg_alias_and_parameters_are_normalised():
    assert serve_headers("image/jpg", "a.jpg")[0] == "image/jpeg"
    assert serve_headers("IMAGE/PNG; charset=binary", "a.png")[0] == "image/png"


def test_active_content_is_never_rendered_inline():
    for ct in (
        "text/html",
        "image/svg+xml",
        "application/xhtml+xml",
        "text/javascript",
        "application/xml",
    ):
        media, headers = serve_headers(ct, "evil.html")
        assert media == "application/octet-stream"
        assert headers["Content-Disposition"].startswith("attachment;")


def test_missing_or_unknown_type_downloads_as_opaque_blob():
    for ct in (None, "", "garbage", "application/x-msdownload"):
        media, headers = serve_headers(ct, "x")
        assert media == "application/octet-stream"
        assert headers["Content-Disposition"].startswith("attachment;")


def test_filename_cannot_break_out_of_the_header():
    _, headers = serve_headers(
        "application/pdf", 'a"; filename="b\r\nX-Evil: 1/../../etc/passwd'
    )
    value = headers["Content-Disposition"]
    assert "\r" not in value and "\n" not in value
    assert "/" not in value and value.count('"') == 2
    _, headers = serve_headers("application/pdf", None)
    assert 'filename="invoice"' in headers["Content-Disposition"]


def test_response_is_not_sniffed_or_cached():
    _, headers = serve_headers("application/pdf", "a.pdf")
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in headers["Cache-Control"]
