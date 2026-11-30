from __future__ import annotations

from dataclasses import dataclass
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
from uuid import uuid4

import fitz  # PyMuPDF
import httpx

from app.config import Settings, get_settings
from app.database.supabase_client import get_supabase_client
from app.safety.url_guard import validate_external_url


class PdfIngestionError(RuntimeError):
    """Raised when downloading, validating, or extracting a PDF fails."""


@dataclass
class ExtractedChunk:
    page_number: int
    chunk_index: int
    section_title: str
    content: str


@dataclass
class ExtractedPdf:
    title: str
    authors: List[str]
    page_count: int
    file_hash: str
    metadata: Dict[str, Any]
    chunks: List[ExtractedChunk]


_WS_RE = re.compile(r"[ \t]+")


def _clean_text(text: str) -> str:
    lines = [_WS_RE.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _guess_section_title(page_text: str) -> str:
    for line in page_text.splitlines():
        stripped = line.strip()
        if 4 <= len(stripped) <= 90 and not stripped.endswith("."):
            return stripped
    return ""


def _chunk_page_text(text: str, page_number: int, max_chars: int = 1600) -> List[ExtractedChunk]:
    cleaned = _clean_text(text)
    if not cleaned:
        return []
    section = _guess_section_title(cleaned)
    if len(cleaned) <= max_chars:
        return [
            ExtractedChunk(
                page_number=page_number,
                chunk_index=0,
                section_title=section,
                content=cleaned,
            )
        ]

    chunks: List[ExtractedChunk] = []
    start = 0
    idx = 0
    overlap = 150
    while start < len(cleaned):
        end = min(len(cleaned), start + max_chars)
        slice_text = cleaned[start:end].strip()
        if slice_text:
            chunks.append(
                ExtractedChunk(
                    page_number=page_number,
                    chunk_index=idx,
                    section_title=section,
                    content=slice_text,
                )
            )
            idx += 1
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return chunks


def extract_pdf_from_bytes(pdf_bytes: bytes, fallback_title: str = "Untitled Paper") -> ExtractedPdf:
    """Parse PDF bytes with PyMuPDF and return metadata plus page-anchored text chunks."""
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF-"):
        raise PdfIngestionError("Uploaded or downloaded content is not a valid PDF file.")

    file_hash = hashlib.sha256(pdf_bytes).hexdigest()

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise PdfIngestionError(f"PyMuPDF failed to open PDF: {exc}") from exc

    try:
        page_count = doc.page_count
        if page_count == 0:
            raise PdfIngestionError("PDF contains zero pages.")

        meta = doc.metadata or {}
        raw_title = (meta.get("title") or "").strip()
        raw_author = (meta.get("author") or "").strip()

        chunks: List[ExtractedChunk] = []
        first_page_headline = ""
        for page_idx in range(page_count):
            page = doc.load_page(page_idx)
            page_text = page.get_text("text") or ""
            if page_idx == 0 and not first_page_headline:
                first_page_headline = _guess_section_title(_clean_text(page_text))
            chunks.extend(_chunk_page_text(page_text, page_number=page_idx + 1))

        if not chunks:
            raise PdfIngestionError(
                "No extractable text found in PDF (scanned image-only PDFs require OCR)."
            )

        title = raw_title if len(raw_title) >= 4 else (first_page_headline or fallback_title)
        authors = [a.strip() for a in re.split(r"[,;]", raw_author) if a.strip()] if raw_author else []

        return ExtractedPdf(
            title=title[:300],
            authors=authors[:20],
            page_count=page_count,
            file_hash=file_hash,
            metadata={
                "producer": meta.get("producer", ""),
                "subject": meta.get("subject", ""),
                "keywords": meta.get("keywords", ""),
            },
            chunks=chunks,
        )
    finally:
        doc.close()


async def download_pdf_from_url(
    raw_url: str,
    settings: Optional[Settings] = None,
) -> tuple[str, bytes]:
    """Validate URL via url_guard and stream PDF bytes within strict size limits."""
    cfg = settings or get_settings()
    safe_url = validate_external_url(raw_url)
    max_bytes = cfg.max_pdf_bytes

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(cfg.tool_timeout_seconds),
        headers={"User-Agent": "StudyPilot-AI/1.0 (+https://github.com/StudyPilot-AI)"},
    ) as client:
        async with client.stream("GET", safe_url) as resp:
            if resp.status_code >= 400:
                raise PdfIngestionError(f"Failed to download PDF (HTTP {resp.status_code}) from {safe_url}")

            final_url = str(resp.url)
            validate_external_url(final_url)

            content_type = (resp.headers.get("content-type") or "").lower()
            declared_len = resp.headers.get("content-length")
            if declared_len and declared_len.isdigit() and int(declared_len) > max_bytes:
                raise PdfIngestionError(
                    f"Remote PDF exceeds maximum allowed size of {cfg.max_pdf_size_mb} MB."
                )

            buffer = bytearray()
            async for chunk in resp.aiter_bytes(chunk_size=65536):
                buffer.extend(chunk)
                if len(buffer) > max_bytes:
                    raise PdfIngestionError(
                        f"Downloaded file exceeds maximum allowed size of {cfg.max_pdf_size_mb} MB."
                    )

            data = bytes(buffer)
            if "pdf" not in content_type and not data.lstrip().startswith(b"%PDF-"):
                raise PdfIngestionError(
                    f"URL did not return a PDF (content-type='{content_type or 'unknown'}')."
                )
            return final_url, data


def persist_ingested_pdf(
    *,
    pdf_bytes: bytes,
    source_type: str,
    fallback_title: str,
    source_url: Optional[str] = None,
    collection: str = "Uncategorized",
    topic_tags: Optional[List[str]] = None,
    user_id: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> dict:
    """Extract PDF content, store file locally, and persist paper + chunks to Supabase."""
    extracted = extract_pdf_from_bytes(pdf_bytes, fallback_title=fallback_title)
    return persist_ingested_extracted(
        raw_bytes=pdf_bytes,
        extracted=extracted,
        file_ext="pdf",
        source_type=source_type,
        source_url=source_url,
        collection=collection,
        topic_tags=topic_tags,
        user_id=user_id,
        settings=settings,
    )


class _ArticleHTMLParser(HTMLParser):
    """Lightweight HTML text extractor skipping scripts, styles, and nav boilerplate."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False
        elif t in {"p", "h1", "h2", "h3", "h4", "li", "br", "section", "article"}:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.text_parts.append(data)


def extract_html_from_bytes(html_bytes: bytes, fallback_title: str = "Web Article") -> ExtractedPdf:
    """Extract readable text chunks from an HTML research page."""
    raw_text = html_bytes.decode("utf-8", errors="ignore")
    parser = _ArticleHTMLParser()
    parser.feed(raw_text)
    parser.close()

    title = _clean_text("".join(parser.title_parts)) or fallback_title
    body = _clean_text("".join(parser.text_parts))
    if len(body) < 100:
        raise PdfIngestionError("Web page contained insufficient readable article text.")

    chunks = _chunk_page_text(body[:40000], page_number=1)
    return ExtractedPdf(
        title=title[:300],
        authors=[],
        page_count=1,
        file_hash=hashlib.sha256(html_bytes).hexdigest(),
        metadata={"content_kind": "html"},
        chunks=chunks,
    )


async def download_url_content(
    raw_url: str,
    settings: Optional[Settings] = None,
) -> tuple[str, bytes, str]:
    """Validate URL via url_guard and download either PDF or HTML article bytes."""
    cfg = settings or get_settings()
    safe_url = validate_external_url(raw_url)
    max_bytes = cfg.max_pdf_bytes

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(cfg.tool_timeout_seconds),
        headers={"User-Agent": "StudyPilot-AI/1.0 (+https://github.com/StudyPilot-AI)"},
    ) as client:
        async with client.stream("GET", safe_url) as resp:
            if resp.status_code >= 400:
                raise PdfIngestionError(f"Failed to fetch URL (HTTP {resp.status_code}) from {safe_url}")

            final_url = str(resp.url)
            validate_external_url(final_url)

            content_type = (resp.headers.get("content-type") or "").lower()
            declared_len = resp.headers.get("content-length")
            if declared_len and declared_len.isdigit() and int(declared_len) > max_bytes:
                raise PdfIngestionError(
                    f"Remote resource exceeds maximum allowed size of {cfg.max_pdf_size_mb} MB."
                )

            buffer = bytearray()
            async for chunk in resp.aiter_bytes(chunk_size=65536):
                buffer.extend(chunk)
                if len(buffer) > max_bytes:
                    raise PdfIngestionError(
                        f"Downloaded resource exceeds maximum allowed size of {cfg.max_pdf_size_mb} MB."
                    )

            data = bytes(buffer)
            if "pdf" in content_type or data.lstrip().startswith(b"%PDF-"):
                return final_url, data, "pdf"
            if "html" in content_type or "text/plain" in content_type:
                return final_url, data, "html"
            raise PdfIngestionError(
                f"Unsupported URL content-type '{content_type or 'unknown'}'. Expected PDF or HTML."
            )


def persist_ingested_extracted(
    *,
    raw_bytes: bytes,
    extracted: ExtractedPdf,
    file_ext: str,
    source_type: str,
    source_url: Optional[str] = None,
    collection: str = "Uncategorized",
    topic_tags: Optional[List[str]] = None,
    user_id: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> dict:
    """Persist already-extracted paper + chunks to Supabase and local storage."""
    cfg = settings or get_settings()
    client = get_supabase_client(cfg)
    dup_q = client.table("papers").select("*").eq("file_hash", extracted.file_hash)
    if user_id:
        dup_q = dup_q.eq("user_id", user_id)
    existing = dup_q.limit(1).execute()
    if existing.data:
        return {"paper": existing.data[0], "chunks_inserted": 0, "deduplicated": True}

    upload_dir: Path = cfg.upload_path
    upload_dir.mkdir(parents=True, exist_ok=True)
    storage_file = upload_dir / f"{extracted.file_hash}.{file_ext}"
    storage_file.write_bytes(raw_bytes)

    paper_id = str(uuid4())
    paper_row = {
        "id": paper_id,
        "user_id": user_id,
        "title": extracted.title,
        "authors": extracted.authors,
        "source_type": source_type,
        "source_url": source_url,
        "file_hash": extracted.file_hash,
        "storage_path": str(storage_file),
        "page_count": extracted.page_count,
        "collection": collection or "Uncategorized",
        "topic_tags": topic_tags or [],
        "status": "ingested",
        "metadata": extracted.metadata,
    }
    inserted_paper = client.table("papers").insert(paper_row).execute()
    paper_record = inserted_paper.data[0] if inserted_paper.data else paper_row

    chunk_rows = [
        {
            "paper_id": paper_id,
            "user_id": user_id,
            "page_number": c.page_number,
            "chunk_index": c.chunk_index,
            "section_title": c.section_title,
            "content": c.content,
        }
        for c in extracted.chunks
    ]
    for i in range(0, len(chunk_rows), 100):
        client.table("paper_chunks").insert(chunk_rows[i : i + 100]).execute()

    return {"paper": paper_record, "chunks_inserted": len(chunk_rows), "deduplicated": False}

