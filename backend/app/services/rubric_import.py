"""Turn an uploaded PDF or Word rubric into the grading form. Unreadable files are rejected."""

import io
import re
import uuid

from fastapi import HTTPException, status

_POINTS = re.compile(r"\((\d+)\s*(?:points?|pts?)\)", re.I)
# "Chief complaint ........ 2 pts" or "Assessment 30" at the end of a line.
_TRAILING_POINTS = re.compile(r"^(?P<label>[A-Za-z][^\n]{1,118}?)[\s.:\-\u2013\u2014]+(?P<points>\d{1,3})\s*(?:points?|pts?)?\s*$", re.I)
_HEADER_WORDS = {"criterion", "criteria", "item", "section", "category", "element", "skill"}
_POINT_WORDS = {"points", "point", "pts", "pt", "score", "max", "max points", "possible", "value", "weight"}
_DETAIL_WORDS = {"description", "details", "detail", "expectation", "expectations", "descriptor", "notes"}
MAX_CRITERIA = 60
_NUMBERED = re.compile(r"^(?:\d+[\).\]]\s+|[-*]\s+)(?P<label>.+)$")


def guide_from_upload(filename: str, payload: bytes) -> dict:
    lower = filename.lower()
    if lower.endswith(".docx"):
        criteria = _docx_table_criteria(payload)
        lines = _docx_lines(payload) if not criteria else []
    elif lower.endswith(".pdf"):
        criteria = []
        lines = _pdf_lines(payload)
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Upload a PDF or Word (.docx) rubric.")
    if not criteria:
        criteria = _criteria(lines) or _trailing_point_criteria(lines)
    criteria = criteria[:MAX_CRITERIA]
    if not criteria:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "No rubric criteria were found. Use a table (criterion, description, points), a heading or numbered line per criterion, or a line ending in its points.",
        )
    return {"file_name": filename, "criteria": criteria}


def _docx_lines(payload: bytes) -> list[tuple[str, bool]]:
    try:
        from docx import Document
    except ImportError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Word support is not installed.") from exc
    document = Document(io.BytesIO(payload))
    lines: list[tuple[str, bool]] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name or "") if paragraph.style is not None else ""
        lines.append((text, style.lower().startswith("heading")))
    if not lines:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "That Word file has no text.")
    return lines


def _pdf_lines(payload: bytes) -> list[tuple[str, bool]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "PDF support is not installed.") from exc
    reader = PdfReader(io.BytesIO(payload))
    lines: list[tuple[str, bool]] = []
    for page in reader.pages:
        for raw in (page.extract_text() or "").splitlines():
            text = raw.strip()
            if text:
                lines.append((text, False))
    if not lines:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "No text could be read from that PDF.")
    return lines


def _criteria(lines: list[tuple[str, bool]]) -> list[dict]:
    found: list[dict] = []
    index = 0
    while index < len(lines):
        text, heading = lines[index]
        points = _points(text)
        label = _POINTS.sub("", text).strip(" :-—–")
        numbered = _NUMBERED.match(label)
        if numbered:
            label = numbered.group("label").strip()
        detail = ""
        if index + 1 < len(lines) and not lines[index + 1][1] and not _NUMBERED.match(lines[index + 1][0]):
            nxt = lines[index + 1][0]
            if len(nxt) > len(label) and (heading or numbered or len(label) <= 80):
                detail = nxt
        if (heading or numbered) and 2 <= len(label) <= 120:
            if detail:
                index += 1
            found.append(_item(label, detail, points))
        index += 1
    return found


def _points(text: str) -> int | None:
    match = _POINTS.search(text)
    return int(match.group(1)) if match else None


def _item(label: str, detail: str, points: int | None) -> dict:
    return {
        "id": uuid.uuid4().hex[:8],
        "label": label,
        "detail": detail,
        "max_points": points,
    }


def _docx_table_criteria(payload: bytes) -> list[dict]:
    """Rubrics are usually tables: one criterion per row, with a points column."""
    try:
        from docx import Document
    except ImportError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Word support is not installed.") from exc
    document = Document(io.BytesIO(payload))
    found: list[dict] = []
    for table in document.tables:
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        rows = [row for row in rows if any(row)]
        if len(rows) < 2:
            continue
        header = [cell.lower() for cell in rows[0]]
        label_col = _column(header, _HEADER_WORDS)
        points_col = _column(header, _POINT_WORDS)
        detail_col = _column(header, _DETAIL_WORDS)
        body = rows[1:]
        if label_col is None:
            # No header row: first column is the criterion, the last numeric column is the points.
            label_col, body = 0, rows
            points_col = points_col if points_col is not None else _numeric_column(rows)
            if points_col == label_col:
                points_col = None
            detail_col = 1 if len(rows[0]) > 2 and points_col != 1 else None
        for row in body:
            label = _cell(row, label_col)
            if not (2 <= len(label) <= 120) or label.lower() in {"total", "total points"}:
                continue
            found.append(
                _item(
                    label,
                    _cell(row, detail_col) if detail_col is not None else "",
                    _first_int(_cell(row, points_col)) if points_col is not None else _points(label),
                )
            )
    return found


def _column(header: list[str], words: set[str]) -> int | None:
    for index, cell in enumerate(header):
        cleaned = re.sub(r"[^a-z ]", "", cell).strip()
        if cleaned in words or any(cleaned.startswith(word) for word in words):
            return index
    return None


def _numeric_column(rows: list[list[str]]) -> int | None:
    width = max(len(row) for row in rows)
    for index in range(width - 1, 0, -1):
        values = [_cell(row, index) for row in rows]
        if sum(1 for value in values if _first_int(value) is not None) >= max(1, len(rows) // 2):
            return index
    return None


def _cell(row: list[str], index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return " ".join(row[index].split())


def _first_int(text: str) -> int | None:
    match = re.search(r"\d{1,3}", text or "")
    return int(match.group(0)) if match else None


def _trailing_point_criteria(lines: list[tuple[str, bool]]) -> list[dict]:
    found = []
    for text, _heading in lines:
        match = _TRAILING_POINTS.match(text.strip())
        if not match:
            continue
        label = match.group("label").strip(" .:-")
        if label.lower().startswith("total"):
            continue
        found.append(_item(label, "", int(match.group("points"))))
    return found


def clean_criteria(items: list[dict]) -> list[dict]:
    """Validate criteria an instructor edited by hand."""
    cleaned = []
    for raw in items[:MAX_CRITERIA]:
        label = " ".join(str(raw.get("label") or "").split())
        if not label:
            continue
        if len(label) > 120:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A criterion name is too long (120 characters max).")
        detail = str(raw.get("detail") or "").strip()[:1000]
        points = raw.get("max_points")
        if points in ("", None):
            points = None
        else:
            try:
                points = int(points)
            except (TypeError, ValueError) as exc:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Points must be a whole number.") from exc
            if points < 0 or points > 1000:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Points must be between 0 and 1000.")
        identifier = str(raw.get("id") or "").strip()[:16] or uuid.uuid4().hex[:8]
        cleaned.append({"id": identifier, "label": label, "detail": detail, "max_points": points})
    if not cleaned:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Add at least one criterion.")
    return cleaned
