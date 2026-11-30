from __future__ import annotations

import fitz
import pytest

from app.services.pdf_service import PdfIngestionError, extract_html_from_bytes, extract_pdf_from_bytes
from app.tools.note_tools import validate_findings_against_chunks


def _make_sample_pdf_bytes(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.set_metadata({"title": "Autonomous Study Agents", "author": "Jane Doe, John Smith"})
    data = doc.tobytes()
    doc.close()
    return data


def test_pymupdf_extracts_metadata_and_page_chunks():
    pdf_bytes = _make_sample_pdf_bytes(
        [
            "Introduction\nAutonomous agents use real tools and verify outcomes before reporting.",
            "Experiments\nOur verification layer reduced hallucinated citations by 94 percent.",
        ]
    )
    extracted = extract_pdf_from_bytes(pdf_bytes)
    assert extracted.title == "Autonomous Study Agents"
    assert extracted.authors == ["Jane Doe", "John Smith"]
    assert extracted.page_count == 2
    assert len(extracted.chunks) == 2
    assert extracted.chunks[0].page_number == 1
    assert extracted.chunks[1].page_number == 2
    assert "reduced hallucinated citations" in extracted.chunks[1].content


def test_invalid_pdf_bytes_rejected():
    with pytest.raises(PdfIngestionError):
        extract_pdf_from_bytes(b"<html>Not a PDF</html>")


def test_grounded_findings_validation():
    chunks = [
        {"page_number": 1, "content": "Autonomous agents use real tools and verify outcomes."},
        {"page_number": 2, "content": "Our verification layer reduced hallucinated citations by 94 percent."},
    ]

    valid, errs = validate_findings_against_chunks(
        [
            {
                "claim": "Verification lowers citation errors",
                "page_number": 2,
                "evidence_quote": "reduced hallucinated citations by 94 percent",
            }
        ],
        chunks,
    )
    assert valid is True
    assert errs == []

    bad_page, errs2 = validate_findings_against_chunks(
        [
            {
                "claim": "Wrong page citation",
                "page_number": 1,
                "evidence_quote": "reduced hallucinated citations by 94 percent",
            }
        ],
        chunks,
    )
    assert bad_page is False
    assert len(errs2) == 1


def test_html_article_extraction_and_short_page_rejection():
    html = b"""
    <html><head><title>Python Overview</title></head>
    <body>
      <nav>Skip menu</nav>
      <article>
        <h1>Python Overview</h1>
        <p>Python is a high-level general-purpose programming language emphasizing readability and clean syntax for beginners and researchers.</p>
      </article>
    </body></html>
    """
    extracted = extract_html_from_bytes(html)
    assert extracted.title == "Python Overview"
    assert extracted.page_count == 1
    assert "emphasizing readability" in extracted.chunks[0].content
    assert "Skip menu" not in extracted.chunks[0].content

    with pytest.raises(PdfIngestionError):
        extract_html_from_bytes(b"<html><body><p>Short</p></body></html>")

