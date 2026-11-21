import io
import subprocess

import pytest
from app import rag_core
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def pdf_bytes(pages=1, encrypted=False):
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=200, height=200)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 10 100 Td (Public synthetic reference.) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("test-password")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_real_isolated_pdf_extraction():
    assert "Public synthetic reference." in rag_core.read_upload(pdf_bytes(), "fixture.pdf")


@pytest.mark.parametrize("kind", ["encrypted", "pages", "malformed", "text"])
def test_pdf_extraction_limits(settings, kind):
    settings.max_pdf_pages = 1
    if kind == "text":
        settings.max_text_chars = 10
    raw = b"%PDF-broken" if kind == "malformed" else pdf_bytes(pages=2 if kind == "pages" else 1, encrypted=kind == "encrypted")
    with pytest.raises(ValueError, match="extraction limits"):
        rag_core.read_upload(raw, "fixture.pdf")


def test_parser_timeout_and_credential_isolation(monkeypatch):
    def timeout(command, **kwargs):
        assert "GROQ_API_KEY" not in kwargs["env"]
        assert "MEDRAG_API_TOKEN" not in kwargs["env"]
        assert command[1] == "-I"
        assert kwargs["timeout"] == 15
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(rag_core.subprocess, "run", timeout)
    with pytest.raises(ValueError, match="time limit"):
        rag_core.read_upload(b"%PDF-fixture", "fixture.pdf")
