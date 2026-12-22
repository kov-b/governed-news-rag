"""Pure-Python multi-format document parsers for customer onboarding (MD/TXT/HTML/DOCX/PDF)."""

from __future__ import annotations

import hashlib
import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from html.parser import HTMLParser
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from gdelt_intel.auth.context import Role

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".md", ".markdown", ".txt", ".html", ".htm", ".docx", ".pdf"}
)

_PDF_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
_PDF_LITERAL_RE = re.compile(rb"\((?:\\.|[^\\)])*\)")
_WS_RE = re.compile(r"[ \t]+")


class ParsedDocument(BaseModel):
    """Normalized document extracted from customer onboarding files or URLs."""

    model_config = ConfigDict(extra="forbid")

    doc_key: str
    title: str
    content: str
    media_type: str
    source_uri: str
    access_role: Role = "analyst"
    byte_length: int


class _HtmlTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        low = tag.lower()
        if low in {"script", "style", "noscript"}:
            self._skip_depth += 1
        elif low == "title":
            self._in_title = True
        elif low in {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "tr"}:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in {"script", "style", "noscript"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif low == "title":
            self._in_title = False
        elif low in {"p", "div", "li", "h1", "h2", "h3", "h4"}:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        self.text_parts.append(data)


def _normalize_text(text: str) -> str:
    lines = [_WS_RE.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_text_from_html(raw_html: str) -> tuple[str, str]:
    """Return `(title, body_text)` from HTML while stripping script/style tags."""
    parser = _HtmlTextExtractor()
    parser.feed(raw_html)
    parser.close()
    title = _normalize_text(" ".join(parser.title_parts))
    body = _normalize_text("".join(parser.text_parts))
    return title, body


def extract_text_from_docx(data: bytes) -> str:
    """Extract paragraph text from a `.docx` ZIP container via `word/document.xml`."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            xml_bytes = zf.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ValueError("Invalid DOCX archive: missing word/document.xml") from exc

    root = ET.fromstring(xml_bytes)  # noqa: S314
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs: list[str] = []
    for p_el in root.iter(f"{w_ns}p"):
        runs = [t_el.text for t_el in p_el.iter(f"{w_ns}t") if t_el.text]
        joined = "".join(runs).strip()
        if joined:
            paragraphs.append(joined)
    return "\n".join(paragraphs)


def _unescape_pdf_literal(raw_token: bytes) -> str:
    inner = raw_token[1:-1]
    out = bytearray()
    i = 0
    while i < len(inner):
        b = inner[i]
        if b == 0x5C and i + 1 < len(inner):  # backslash escape
            nxt = inner[i + 1]
            esc_map = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("("): 40, ord(")"): 41, 92: 92}
            if nxt in esc_map:
                out.append(esc_map[nxt])
                i += 2
                continue
        out.append(b)
        i += 1
    return out.decode("utf-8", errors="ignore")


def extract_text_from_pdf(data: bytes) -> str:
    """Extract text runs from uncompressed or zlib-compressed PDF content streams."""
    if not data.lstrip().startswith(b"%PDF"):
        raise ValueError("Invalid PDF header")

    extracted_segments: list[str] = []
    for match in _PDF_STREAM_RE.finditer(data):
        stream_bytes = match.group(1)
        try:
            decoded = zlib.decompress(stream_bytes)
        except zlib.error:
            decoded = stream_bytes
        literals = [
            _unescape_pdf_literal(tok.group(0)) for tok in _PDF_LITERAL_RE.finditer(decoded)
        ]
        if literals:
            extracted_segments.append(" ".join(s for s in literals if s.strip()))

    if not extracted_segments:
        # Fallback for plain literal text embedded outside explicit stream blocks.
        literals = [_unescape_pdf_literal(tok.group(0)) for tok in _PDF_LITERAL_RE.finditer(data)]
        extracted_segments.extend(s for s in literals if s.strip())

    return _normalize_text("\n".join(extracted_segments))


def _derive_title(name: str, text: str, explicit_title: str = "") -> str:
    if explicit_title.strip():
        return explicit_title.strip()[:200]
    for line in text.splitlines():
        clean = line.lstrip("#").strip()
        if clean:
            return clean[:200]
    return Path(name).stem[:200] or "Untitled Document"


def parse_bytes(
    name: str,
    data: bytes,
    *,
    source_uri: str = "",
    access_role: Role = "analyst",
) -> ParsedDocument:
    """Parse bytes into a normalized `ParsedDocument` based on file extension."""
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {suffix or '<none>'}")

    explicit_title = ""
    if suffix in {".md", ".markdown", ".txt"}:
        content = _normalize_text(data.decode("utf-8", errors="replace"))
        media_type = "text/markdown" if suffix in {".md", ".markdown"} else "text/plain"
    elif suffix in {".html", ".htm"}:
        explicit_title, content = extract_text_from_html(data.decode("utf-8", errors="replace"))
        media_type = "text/html"
    elif suffix == ".docx":
        content = _normalize_text(extract_text_from_docx(data))
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        content = extract_text_from_pdf(data)
        media_type = "application/pdf"

    if not content.strip():
        raise ValueError(f"Parsed document has empty text content: {name}")

    doc_key = hashlib.sha256(f"{name}:{source_uri}:{content}".encode()).hexdigest()[:16]
    return ParsedDocument(
        doc_key=doc_key,
        title=_derive_title(name, content, explicit_title),
        content=content,
        media_type=media_type,
        source_uri=source_uri or f"file://{name}",
        access_role=access_role,
        byte_length=len(data),
    )


def parse_file(
    path: Path,
    *,
    access_role: Role = "analyst",
    root_dir: Path | None = None,
) -> ParsedDocument:
    """Read and parse an on-disk onboarding file."""
    rel = str(path.relative_to(root_dir)) if root_dir is not None else path.name
    return parse_bytes(
        rel,
        path.read_bytes(),
        source_uri=f"file://{rel}",
        access_role=access_role,
    )
