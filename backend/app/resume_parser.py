"""Resume text extraction and field parsing (name, email, phone, experience)."""
import io
import re
from datetime import date
from pathlib import Path

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\d[\s-]?){9,11}\d")
YEARS_RE = re.compile(r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:years?|yrs?)", re.I)

SKIP_WORDS = {
    "summary", "resume", "curriculum vitae", "cv", "profile", "objective",
    "career objective", "professional summary", "contact", "contact details",
    "personal details", "experience", "education", "skills", "technical skills",
    "declaration", "about me", "work experience", "address", "page",
}
NAME_LINE_RE = re.compile(r"^[A-Za-z][A-Za-z.'\- ]{1,38}$")
RANGE_RE = re.compile(
    r"((?:19|20)\d{2})\s*(?:-|\u2013|\u2014|to)\s*(present|current|now|till date|(?:19|20)\d{2})",
    re.I,
)
EDU_WORDS = (
    "b.tech", "btech", "b.e", "bachelor", "master", "mba", "degree", "university",
    "college", "school", "hsc", "ssc", "diploma", "graduat",
)


def extract_text(filename: str, content: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    if name.endswith(".docx"):
        from docx import Document

        doc = Document(io.BytesIO(content))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.extend(cell.text for cell in row.cells)
        return "\n".join(parts)
    if name.endswith(".txt"):
        return content.decode("utf-8", errors="ignore")
    raise ValueError("Unsupported file type (use .pdf, .docx or .txt)")


def guess_name(text: str, filename: str, email: str = "") -> str:
    for line in text.splitlines()[:25]:
        line = line.strip(" \t|-\u2013\u2022")
        if not line or ":" in line or "@" in line:
            continue
        words = line.split()
        if line.lower() in SKIP_WORDS or any(w.lower().strip(".") in SKIP_WORDS for w in words):
            continue
        if 1 <= len(words) <= 4 and NAME_LINE_RE.match(line):
            return line.title()
    if email:
        local = re.sub(r"[\d_.]+", " ", email.split("@")[0]).strip()
        if local:
            return local.title()
    return Path(filename).stem.replace("_", " ").replace("-", " ").title()


def years_from_ranges(text: str) -> int:
    starts, ends = [], []
    now = date.today().year
    for line in text.splitlines():
        if any(w in line.lower() for w in EDU_WORDS):
            continue
        for a, b in RANGE_RE.findall(line):
            start = int(a)
            end = now if not b.isdigit() else int(b)
            if start <= end <= now:
                starts.append(start)
                ends.append(end)
    return min(max(max(ends) - min(starts), 0), 40) if starts else 0


def parse_resume(filename: str, text: str) -> dict:
    email = EMAIL_RE.search(text)
    phone = PHONE_RE.search(text)
    years = [int(y) for y in YEARS_RE.findall(text) if int(y) <= 40]
    email_s = email.group(0) if email else ""
    return {
        "filename": filename,
        "name": guess_name(text, filename, email_s),
        "email": email_s,
        "phone": phone.group(0).strip() if phone else "",
        "experience_years": max(years) if years else years_from_ranges(text),
        "text": text,
    }
