"""Turn uploaded files into page-marked plain text.

Every document is stored as text with '--- PAGE n ---' marker lines, so a citation
(doc, page, line range) can always be resolved back to the exact source line.
"""
import io
import re
from pathlib import Path

from .errors import ValidationError

SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf"}
PAGE_RE = re.compile(r"^---\s*PAGE\s+(\d+)\s*---\s*$", re.IGNORECASE)


def check_extension(file_name: str) -> None:
    ext = Path(file_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{ext or file_name}'. Allowed: {sorted(SUPPORTED_EXTENSIONS)}"
        )


def load_text(file_name: str, data: bytes) -> str:
    check_extension(file_name)
    if Path(file_name).suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            pages = [(p.extract_text() or "") for p in reader.pages]
        except Exception as exc:  # corrupt / encrypted PDF
            raise ValidationError(f"Could not read PDF '{file_name}': {exc}") from exc
        return "\n".join(f"--- PAGE {i} ---\n{t}" for i, t in enumerate(pages, start=1))
    return data.decode("utf-8", errors="replace")


def split_pages(text: str) -> list:
    """Return [(page_number, [lines])]. Text with no markers is one page.

    Line numbers are 1-based within a page; marker lines are not counted.
    """
    pages, current_no, current = [], 1, []
    seen_marker = False
    for line in text.splitlines():
        m = PAGE_RE.match(line.strip())
        if m:
            if seen_marker or current:
                pages.append((current_no, current))
            current_no, current, seen_marker = int(m.group(1)), [], True
        else:
            current.append(line)
    pages.append((current_no, current))
    return pages


def get_lines(text: str, page: int, line_range: str) -> list:
    """Resolve a citation back to numbered source lines: [(line_no, text)]."""
    start, _, end = line_range.partition("-")
    start, end = int(start), int(end or start)
    for page_no, lines in split_pages(text):
        if page_no == page:
            return [(n, lines[n - 1]) for n in range(start, end + 1) if 1 <= n <= len(lines)]
    return []
