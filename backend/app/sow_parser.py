"""Structured, section-aware extraction for individual customer SOW/JD files.

Uses the filename for the SOW reference, then extracts role, responsibilities,
JD/skills, education/experience and table-like acceptance criteria. It does not
invent missing values; recruiter review is required before database save.
"""
from __future__ import annotations

import io
import re
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Iterable

SKILL_TERMS = [
    "AUTOSAR", "BSW", "MCAL", "RTE", "Embedded C", "Embedded Linux", "Linux",
    "Yocto", "C", "C++", "Python", "Perl", "Shell", "CAN FD", "CAN", "FlexRay",
    "UDS", "J1939", "ISO 14229", "ISO 26262", "MISRA", "ASPICE", "CMMI",
    "FreeRTOS", "SafeRTOS", "uC/OS", "RTOS", "NVM", "Ethernet", "MQTT",
    "Modbus TCP", "BACnet/IP", "I2C", "SPI", "UART", "BSP", "Device Drivers",
    "Azure", "Azure Cloud", "Kubernetes", "Docker", "Ansible", "GitLab", "CI/CD",
    "Debian", "Jenkins", "Git", "Gerrit", "CANoe", "CANalyzer", "CAPL", "Lauterbach",
    "INCA", "CANape", "DOORS", "JIRA", "Enterprise Architect", "Tessy", "RTRT", "TPT",
    "HIL", "SIL", "FlexRay", "TCP/IP", "OPC UA", "PLC", "CODESYS",
    "Functional Safety", "Static Code Analysis", "MISRA Compliance", "Debugging",
    "Software Integration", "Unit Testing", "Integration Testing", "DevOps",
    "Cloud Administration", "Azure Administration", "GitLab CI/CD",
]

HEADING_STOP = [
    r"^\s*(?:2\s+)?References\b", r"^\s*3\s+Requirements\b",
    r"^\s*Project Activities", r"^\s*Resource Plan", r"^\s*Resource Plan/Demand",
    r"^\s*Project Deliverables", r"^\s*Key Performance Indicator",
    r"^\s*Out of Scope", r"^\s*Schedules?/Milestones?", r"^\s*Work Location",
    r"^\s*Acceptance criteria for committed", r"^\s*Progress/Compliance",
    r"^\s*Transmission/Delivery", r"^\s*Third Party", r"^\s*Open-Source",
    r"^\s*Communication", r"^\s*General\s*$",
]

def _normalise(text: str) -> str:
    text = text.replace("\x00", " ").replace("\u00a0", " ")
    text = text.replace("\u2022", "\n• ").replace("\uf0b7", "\n• ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def _find_executable(names: list[str]) -> str | None:
    """Find LibreOffice/antiword on Windows or Linux."""
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "LibreOffice" / "program" / "soffice.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "LibreOffice" / "program" / "soffice.exe",
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
    return None


def _extract_docx_file(path: Path) -> str:
    """Extract DOCX paragraphs and tables in their original document order."""
    from docx import Document
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.table import CT_Tbl
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    doc = Document(str(path))
    parts = []

    def iter_blocks(container):
        if hasattr(container, "element"):
            parent = container.element.body
        else:
            parent = container._tc

        for child in parent.iterchildren():
            if isinstance(child, CT_P):
                yield Paragraph(child, container)
            elif isinstance(child, CT_Tbl):
                yield Table(child, container)

    def walk(container):
        for block in iter_blocks(container):
            if isinstance(block, Paragraph):
                value = block.text
                if value and value.strip():
                    parts.append(value)
            elif isinstance(block, Table):
                for row in block.rows:
                    for cell in row.cells:
                        walk(cell)

    walk(doc)
    return _normalise("\n".join(parts))

def _convert_doc_with_word(source: Path, out_dir: Path) -> Path | None:
    """Use installed Microsoft Word desktop via COM to convert .doc to .docx on Windows."""
    if os.name != "nt":
        return None
    word = None
    doc = None
    com_initialized = False
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        com_initialized = True
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(
            str(source.resolve()), ReadOnly=True, AddToRecentFiles=False,
            ConfirmConversions=False, NoEncodingDialog=True
        )
        target = out_dir / f"{source.stem}.docx"
        # wdFormatXMLDocument = 12 (DOCX)
        doc.SaveAs2(str(target.resolve()), FileFormat=12)
        doc.Close(False)
        doc = None
        if target.exists() and target.stat().st_size > 0:
            return target
    except Exception as exc:
        raise ValueError(
            "Microsoft Word conversion failed. Confirm Word desktop is installed and activated, "
            "then install pywin32 in the TalentFlow virtual environment. Details: " + str(exc)
        ) from exc
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        if com_initialized:
            try:
                import pythoncom
                pythoncom.CoUninitialize()
            except Exception:
                pass
    return None


def _extract_legacy_doc(content: bytes) -> str:
    """Extract binary Word .doc using Word COM, LibreOffice, or Antiword."""
    antiword = _find_executable(["antiword"])
    soffice = _find_executable(["soffice", "libreoffice"])
    with tempfile.TemporaryDirectory(prefix="talentflow_doc_") as temp_dir:
        root = Path(temp_dir)
        source = root / "source.doc"
        source.write_bytes(content)

        # Preferred on Windows desktops that already have Microsoft Office installed.
        if os.name == "nt":
            converted = _convert_doc_with_word(source, root)
            if converted:
                return _extract_docx_file(converted)

        if antiword:
            proc = subprocess.run([antiword, str(source)], capture_output=True, text=True, timeout=60)
            if proc.returncode == 0 and proc.stdout.strip():
                return _normalise(proc.stdout)
        if soffice:
            out_dir = root / "converted"
            out_dir.mkdir()
            proc = subprocess.run(
                [soffice, "--headless", "--convert-to", "txt:Text", "--outdir", str(out_dir), str(source)],
                capture_output=True, text=True, timeout=90,
            )
            converted_txt = out_dir / "source.txt"
            if proc.returncode == 0 and converted_txt.exists():
                return _normalise(converted_txt.read_text(encoding="utf-8", errors="replace"))
    raise ValueError(
        "Could not convert this legacy .DOC file. On Windows, install pywin32 in the active "
        "TalentFlow virtual environment and ensure Microsoft Word desktop is installed and activated. "
        "Alternatively install LibreOffice or Antiword."
    )


def _extract_text(filename: str, content: bytes) -> str:
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
            chunks = []
            for page in reader.pages:
                chunks.append(page.extract_text(extraction_mode="layout") or page.extract_text() or "")
            return _normalise("\n".join(chunks))
        if ext == ".docx":
            with tempfile.TemporaryDirectory(prefix="talentflow_docx_") as temp_dir:
                path = Path(temp_dir) / Path(filename).name
                path.write_bytes(content)
                return _extract_docx_file(path)
        if ext == ".doc":
            return _extract_legacy_doc(content)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not read this {ext.upper()} document: {exc}") from exc
    raise ValueError("Supported formats are PDF, DOCX and legacy Word DOC")

def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip(" \t\r\n:;|•-")


def _filename_sow(filename: str) -> str:
    stem = Path(filename).stem
    m = re.match(r"^\s*(\d{4,})(?=$|[_\-\s.])", stem)
    if m:
        return m.group(1)
    m = re.search(r"(SOW[_ -]?JD[_ -]?\d{3,}[_ -]?\d{4}[_ -]?\d+)", Path(filename).name, re.I)
    if m:
        return re.sub(r"[ -]+", "_", m.group(1)).upper()
    m = re.search(r"(SOW[_ -]?\d[\w-]*)", stem, re.I)
    return re.sub(r"[ -]+", "_", m.group(1)).upper() if m else ""

def _lines(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]


def _find_heading(lines: list[str], patterns: Iterable[str]):
    for i, line in enumerate(lines):
        if re.search(r"\.{2,}\s*\d+\s*$", line):
            continue
        if re.match(r"^\d+(?:\.\d+)*\s+.+\s+\d+\s*$", line):
            continue
        for pat in patterns:
            if re.search(pat, line, re.I):
                return i
    return -1

def _section(text: str, headings: Iterable[str], stop_patterns=HEADING_STOP, max_chars=5000) -> str:
    lines = _lines(text)
    start = _find_heading(lines, headings)
    if start < 0:
        return ""
    # A heading may share its content on the same line, e.g. "Scope of Work - ..."
    first = lines[start]
    tail = re.sub(r"^.*?(?::|\bRequirements\b)\s*", "", first, flags=re.I).strip()
    out = [tail] if tail and len(tail) > 12 else []
    for line in lines[start + 1:]:
        if any(re.search(p, line, re.I) for p in stop_patterns):
            break
        # avoid copying page footer / document control metadata
        if re.search(r"©|uncontrolled copy|Page \d+ of \d+", line, re.I):
            continue
        out.append(line)
        if sum(map(len, out)) >= max_chars:
            break
    return _clean(" ".join(out))[:max_chars]

def _heading_block(text: str, headings: Iterable[str], stop_patterns=HEADING_STOP, max_chars=4000) -> str:
    return _section(text, headings, stop_patterns, max_chars)

def _experience(text: str):
    """Return an explicit experience range; otherwise apply approved defaults."""
    # Prefer a clearly labelled experience section to avoid unrelated numbers.
    labelled = re.search(
        r"(?:experience|work\s+experience|relevant\s+experience)\s*"
        r"(?:required|range)?\s*[:\-]?\s*"
        r"(\d{1,2})\s*(?:-|\u2013|\u2014|to)\s*(\d{1,2})\s*(?:years?|yrs?)\b",
        text, re.I
    )
    if labelled:
        low, high = int(labelled.group(1)), int(labelled.group(2))
        return (low, high, _clean(labelled.group(0))) if high >= low else (2, 5, "")

    m = re.search(
        r"(?<!\d)(\d{1,2})\s*(?:-|\u2013|\u2014|to)\s*(\d{1,2})\s*(?:years?|yrs?)\b",
        text, re.I
    )
    if m:
        low, high = int(m.group(1)), int(m.group(2))
        if high >= low:
            return low, high, _clean(m.group(0))

    m = re.search(
        r"(\d{1,2})\s*\+\s*(?:years?|yrs?)\s+(?:of\s+)?experience",
        text, re.I
    )
    if m:
        years = int(m.group(1))
        return years, years, _clean(m.group(0))

    m = re.search(
        r"(\d{1,2})\s*(?:years?|yrs?)\s+(?:of\s+)?(?:relevant\s+)?experience",
        text, re.I
    )
    if m:
        years = int(m.group(1))
        return years, years, _clean(m.group(0))

    # Approved TalentFlow defaults when the document contains no usable value.
    return 2, 5, ""

def _role_title(text: str, filename: str) -> str:
    generic = {
        "skill", "skills", "skill set", "technical skills", "mandatory",
        "mandatory skills", "requirements", "description", "including",
        "role", "position", "job description", "expected skill set",
        "good to have", "preferred skills", "responsibilities",
    }

    def valid(value):
        value = _clean(value).strip(" :.-_")
        if not value or len(value) > 120:
            return ""
        folded = value.casefold()
        if folded in generic:
            return ""
        if re.match(
            r"^(?:skill|skills|including|description|requirements|location|"
            r"business model|experience|good to have|mandatory|preferred)\b",
            value, re.I
        ):
            return ""
        if re.search(r"\b(?:refer below|annexure|bgsw shall|service provider|"
                     r"vendor shall|scope of work|not in scope)\b", value, re.I):
            return ""
        return value

    lines = _lines(text)

    # Explicit role/title labels have the highest priority.
    for i, line in enumerate(lines):
        m = re.match(r"^(?:Job\s+Title|Position\s+Title|Position|Role\s+Title|Role)\s*:\s*(.+)$", line, re.I)
        if m:
            candidate = valid(m.group(1))
            if candidate:
                return candidate
        if re.match(r"^(?:Job\s+Title|Position\s+Title|Position|Role\s+Title|Role)\s*:\s*$", line, re.I):
            if i + 1 < len(lines):
                candidate = valid(lines[i + 1])
                if candidate and re.search(
                    r"\b(?:Engineer|Developer|Architect|Manager|Analyst|Technician|Specialist|Consultant)\b",
                    candidate, re.I
                ):
                    return candidate

    # Structured metadata fallback is accepted only when it resembles a role,
    # never for generic values such as "Skill" or "including".
    for line in lines:
        m = re.match(r"^Description\s+(.+?)\s*$", line, re.I)
        if not m:
            continue
        metadata_title = re.sub(r"[_-]+", " ", m.group(1)).strip()
        candidate = valid(metadata_title)
        if candidate and re.search(
            r"\b(?:Engineer|Developer|Architect|Manager|Analyst|Technician|Specialist|Consultant)\b",
            candidate, re.I
        ):
            return candidate[:120]

    # Filename fallback, with common concatenated role tokens normalised.
    stem = Path(filename).stem
    stem = re.sub(r"^\s*\d{4,}[_\-\s]*", "", stem)
    stem = re.sub(r"(?i)SOW", " ", stem)
    stem = re.sub(r"(?i)EPT\d+", " ", stem)
    stem = re.sub(r"(?i)Replacement\s*JD$", " ", stem)
    stem = re.sub(r"(?i)ReplacementJD$", " ", stem)
    stem = re.sub(r"(?i)JD$", " ", stem)
    stem = re.sub(r"[_-]+", " ", stem)
    stem = re.sub(r"(?i)EmbeddedDevelopers?", "Embedded Developer", stem)
    stem = re.sub(r"(?i)SoftwareDevelopers?", "Software Developer", stem)
    stem = re.sub(r"(?i)EmbeddedEngineers?", "Embedded Engineer", stem)
    stem = re.sub(r"(?i)SoftwareEngineers?", "Software Engineer", stem)
    stem = re.sub(r"\s+", " ", stem).strip(" _-")
    candidate = valid(stem)
    return candidate[:120] if candidate else "Role title not identified"

def _extract_acceptance(text: str) -> str:
    lines = _lines(text)
    starts = []
    for i, line in enumerate(lines):
        if re.search(r"\.{3,}\s*\d+\s*$", line):
            continue
        if re.search(r"Acceptance\s+Criteria|Definition\s+of\s+Done", line, re.I):
            starts.append(i)
    # Prefer the detailed project activity table, not the generic SOW table of contents.
    if starts:
        start = starts[-1]
        out = []
        for line in lines[start:start+18]:
            if re.search(r"^\s*(?:Resource Plan|Project Deliverables|Key Performance Indicator|Out of Scope|4\s+Progress|5\s+Work Location)", line, re.I):
                break
            if not re.search(r"^Activity\s+Project|^Activity\s+Name", line, re.I):
                out.append(line)
        value = _clean(" ".join(out))
        if len(value) > 35:
            return value[:3500]
    return _section(text, [r"Acceptance Criteria", r"Definition of Done"], [
        r"^\s*Resource Plan", r"^\s*Project Deliverables",
        r"^\s*Key Performance Indicator", r"^\s*Out of Scope",
    ], 3500)


def _extract_skill_sections(text: str) -> tuple[list[str], list[str]]:
    """Extract mandatory/desirable skills from headings, bullets and skill tables.

    Source statements are retained as evidence. Annexure references are not
    followed or interpreted; only content present in this document is used.
    """
    lines = _lines(text)
    mandatory_headers = re.compile(
        r"^(?:expected\s+skill\s+set|mandatory(?:\s+skills?)?|required\s+skills?|"
        r"must\s+have(?:\s+skills?)?|technical\s+skills|skill\s+set)\s*:?\s*(.*)$",
        re.I,
    )
    desirable_headers = re.compile(
        r"^(?:good\s+to\s+have(?:\s+skills?)?|desirable\s+skills?|"
        r"preferred\s+skills?|nice\s+to\s+have)\s*:?\s*(.*)$",
        re.I,
    )
    table_header = re.compile(r"^mandatory\s*/\s*preferred\s+skills?\s*:?\s*$", re.I)
    table_column = re.compile(r"^(?:technical\s+skills|mandatory\s+or\s+preferred\??|"
                              r"min\.?\s*yrs?.*|s\.?\s*no\.?)$", re.I)
    stop_headers = re.compile(
        r"^(?:experience\s*(?:range)?\s*:|education\b|qualification\b|deliverables\b|"
        r"tasks\s*/?\s*responsibilities\b|responsibilities\b|scope\s+of\s+work\b|"
        r"work\s+location\b|location\s*:|acceptance\s+criteria\b|end\s+results\b|"
        r"schedules?\b|additional\s+information\b|references?\b|requirements\b|"
        r"time\s*&\s*material\b|progress\s*/\s*compliance\b|transmission\s*/\s*delivery\b|"
        r"third\s+party\b|open\s+source\b|communication\b|general\s*$|"
        r"project\s+activities\b|resource\s+plan\b|project\s+deliverables\b|"
        r"key\s+performance\s+indicator\b|out\s+of\s+scope\b|the\s+job\s+is\s+for\b|"
        r"purchase\s+order\s+info\b|project\s+overview\b|softskills\b)",
        re.I,
    )

    buckets = {"mandatory": [], "desirable": []}
    active = None
    in_skill_table = False
    waiting_for_skill = False
    pending_skill = None

    def add(bucket, value):
        value = re.sub(r"\s+", " ", value or "").strip(" \t-*â€¢.:;")
        if not value:
            return
        # Annexure references are intentionally ignored.
        if re.match(r"^(?:refer\s+annexure|see\s+annexure|annexure\s*[-:]?)\b", value, re.I):
            return
        # Reject generic SOW/vendor-management prose that is not a skill.
        if re.match(
            r"^(?:refer\s+below|bgsw\s+shall|the\s+service\s+provider|"
            r"service\s+provider\s+shall|vendor\s+shall|supplier\s+shall|"
            r"the\s+vendor\s+shall|not\s+in\s+scope|scope\s+of\s+work|"
            r"the\s+following\s+activities|activities\s+in\s+a\s+month|"
            r"resource\s+replacement|replacement\s+of\s+resources|"
            r"communication\s+model|service\s+hours|purchase\s+order)\b",
            value, re.I
        ):
            return
        if len(value) > 260:
            return
        buckets[bucket].append(value)
    for raw_line in lines:
        value = raw_line.strip(" \t-*â€¢")
        if not value:
            continue

        if table_header.match(value):
            in_skill_table = True
            active = None
            waiting_for_skill = False
            pending_skill = None
            continue

        if in_skill_table:
            if table_column.match(value):
                continue
            if re.fullmatch(r"\d{1,3}", value):
                waiting_for_skill = True
                pending_skill = None
                continue
            if re.fullmatch(r"\d{1,2}\s*(?:-|â€“|to)\s*\d{1,2}\s*(?:years?|yrs?).*", value, re.I):
                continue
            if value.casefold() in {"mandatory", "must have"}:
                if pending_skill:
                    add("mandatory", pending_skill)
                pending_skill = None
                waiting_for_skill = False
                continue
            if value.casefold() in {"preferred", "desirable", "good to have"}:
                if pending_skill:
                    add("desirable", pending_skill)
                pending_skill = None
                waiting_for_skill = False
                continue
            if waiting_for_skill and pending_skill is None:
                pending_skill = value
                waiting_for_skill = False
                continue
            # Some Word/PDF table extractions merge a skill with its evidence
            # or wrap a long skill over multiple lines. Preserve the text.
            if pending_skill:
                pending_skill = pending_skill + " " + value
                continue
            if stop_headers.match(value):
                in_skill_table = False
                pending_skill = None
                active = None
            continue

        if re.match(r"^\d+(?:\.\d+)*\s+.+\s+\d+\s*$", value):
            active = None
            continue

        m = mandatory_headers.match(value)
        if m:
            active = "mandatory"
            tail = m.group(1).strip()
            if tail and tail != "*":
                add(active, tail)
            continue

        m = desirable_headers.match(value)
        if m:
            active = "desirable"
            tail = m.group(1).strip()
            if tail and tail != "*":
                add(active, tail)
            continue

        if stop_headers.match(value) or re.match(r"^\d+(?:\.\d+)*\s+", value):
            active = None
            continue

        if active:
            add(active, value)

    def deduplicate(items):
        result, seen = [], set()
        for item in items:
            item = re.sub(r"\s+", " ", item).strip(" .:;")
            if not item or len(item) < 2 or len(item) > 500:
                continue
            key = re.sub(r"[^a-z0-9]+", "", item.casefold())
            if key and key not in seen:
                seen.add(key)
                result.append(item)
        return result

    return deduplicate(buckets["mandatory"]), deduplicate(buckets["desirable"])

def _extract_skills(text: str) -> str:
    mandatory, _ = _extract_skill_sections(text)
    return ", ".join(mandatory)



def parse_sow_document(filename: str, content: bytes) -> dict:
    text = _extract_text(filename, content)
    if len(text.strip()) < 40:
        raise ValueError("No readable text found. This may be a scanned PDF; OCR support is not included.")
    lines = _lines(text)
    sow = _filename_sow(filename)
    if not sow:
        m = re.search(r"(SOW[_ -]?JD[_ -]?\d+[_ -]?\d{4}[_ -]?\d+)", text, re.I)
        sow = re.sub(r"[ -]+", "_", m.group(1)).upper() if m else ""

    company = bool(re.search(r"Bosch Global Software Technologies|BGSW", text, re.I))
    title = _role_title(text, filename)

    # Job description / scope: prefer the actual scope section and avoid generic company intro.
    description = _section(text, [
        r"^\s*1\.2\s+Scope of Work", r"^\s*Scope of Work\s*$",
        r"^\s*Project Overview\s*$",
    ], [
        r"^\s*2\s+References", r"^\s*3\s+Requirements",
        r"^\s*Sl\.?\s*No\.?\s*$",
        r"^\s*Requirements\s*$",
        r"^\s*Description\s*$",
        r"^\s*Skill\s+set\s*$",
        r"^\s*Tasks\s*/?\s*Responsibilities\s*:?\s*$",
        r"^\s*Expected\s+Skill\s+Set\s*:?\s*$",
        r"^\s*Good\s+to\s+Have\s+Skills?\s*:?\s*$",
        r"^\s*Experience\s*:",
        r"^\s*Project Activities", r"^\s*Resource Plan",
        r"^\s*Project Deliverables", r"^\s*Key Performance Indicator",
        r"^\s*Out of Scope",
    ], 5000)
    if not description:
        # For conventional JDs, use the role overview before responsibilities or qualifications.
        lines_intro = _lines(text)
        stop = _find_heading(lines_intro, [r"^\s*KEY RESPONSIBILITIES\s*$", r"^\s*Key Responsibilities\s*$",
                                           r"^\s*Qualifications\s*$", r"^\s*Tasks\s*/?\s*Responsibilities\s*:?"])
        if stop > 0:
            intro = " ".join(lines_intro[:stop])
            intro = re.sub(r"^.*?Job Description\s*:?\s*", "", intro, flags=re.I)
            description = _clean(intro)[:2500]

    responsibilities = _section(text, [
        r"Roles and responsibilities", r"Responsibilities", r"Key Responsibilities",
        r"Project Activities and Milestone", r"Work package\s*\(list of tasks\)",
    ], [
        r"^\s*Qualifications\b", r"^\s*Preferred Experience\b",
        r"^\s*Required Experience\b", r"^\s*Additional Information\b",
        r"^\s*Education and Work Experience\b", r"^\s*Education\s*/\s*Work Experience\b",
        r"^\s*Resource Plan", r"^\s*Project Deliverables",
        r"^\s*Key Performance Indicator", r"^\s*Out of Scope",
        r"^\s*Expected\s+Skill\s+Set\s*:?\s*$",
        r"^\s*Good\s+to\s+Have\s+Skills?\s*:?\s*$",
        r"^\s*Experience\s*:",
    ], 5000)

    responsibilities = re.sub(
        r"^\s*Tasks\s*/?\s*Responsibilities\s*:\s*\*?\s*",
        "", responsibilities, count=1, flags=re.I
    )
    # Include explicit role description / purpose paragraph if Scope section is mostly a table.
    if not responsibilities:
        responsibilities = _section(text, [
            r"Responsible for", r"Job Responsibilities", r"Role and Responsibilities",
        ], HEADING_STOP, 3500)
    if not responsibilities:
        m_role = re.search(r"(The job is for the role.*?)(?=Project Activities|Project Deliverables|Key Performance Indicator|Out of Scope|$)", text, re.I|re.S)
        if m_role:
            responsibilities = _clean(m_role.group(1))[:3500]

    # Explicit education/work experience section, preserving original wording for reviewer.
    education_experience = _section(text, [
        r"Education and Work Experience Requirements?",
        r"Education\s*/\s*Work Experience",
        r"Preferred Experience", r"Required Experience",
    ], [
        r"^\s*Additional Information\b", r"^\s*Equal Opportunity\b",
        r"^\s*About (?:the )?Company\b", r"^\s*Company Overview\b",
        r"^\s*2\s+References", r"^\s*3\s+Requirements",
        r"^\s*Project Activities", r"^\s*Resource Plan",
        r"^\s*Project Deliverables", r"^\s*Key Performance Indicator",
        r"^\s*Out of Scope",
    ], 2500)
    min_exp, max_exp, exp_text = _experience(text)

    # If the role has a Required Skills list, capture it and map known technical terms.
    mandatory_skills, desirable_skills = _extract_skill_sections(text)
    skills = ', '.join(mandatory_skills)
    desirable_skills_text = ', '.join(desirable_skills)

    location = ""
    m = re.search(r"Location/Plant\s+(.+?)(?=\s{2,}(?:Outsourcing|Currency|Company|Department)|\n)", text, re.I)
    if m:
        location = _clean(m.group(1))
    if not location:
        m = re.search(r"\b(?:Work\s+)?Location\s*:\s*\[?([A-Za-z0-9 ,()/.-]{2,100}?)\]?(?=\s|$)", text, re.I)
        if m:
            location = _clean(m.group(1).split("|")[0])

    openings = None
    for pat in [
        r"No\.?\s*of\s*Positions?\s*:?\s*(\d+)",
        r"No\.?\s*of\s*Resource\s+(\d+)",
        r"No\.?\s*of\s*\n?\s*Resource\s+(\d+)",
        r"Grade\s*[0-9A-Za-z]+\s+(\d+)\s+\d+\s+MON",
    ]:
        m = re.search(pat, text, re.I)
        if m:
            openings = int(m.group(1)); break

    if openings is None:
        openings = 1

    duration = 0
    m = re.search(r"Duration\s+(\d+)\s*(?:MON|MONTHS?)", text, re.I)
    if not m:
        m = re.search(r"Grade\s*[0-9A-Za-z]+\s+\d+\s+(\d+)\s+MON", text, re.I)
    if m:
        duration = int(m.group(1))

    grade = ""
    m = re.search(r"\b(Grade\s*[0-9A-Za-z]+)\s+\d+\s+\d+\s+MON", text, re.I)
    if m:
        grade = _clean(m.group(1))

    deliverables = _section(text, [r"Project Deliverables", r"End results/Deliverables"], [
        r"^\s*Key Performance Indicator", r"^\s*Out of Scope",
    ], 2500)
    acceptance = _extract_acceptance(text)
    project_domain = _section(text, [r"Project Overview"], [
        r"^\s*Project Activities", r"^\s*Resource Plan", r"^\s*Project Deliverables",
    ], 1200)

    missing = []
    for key, value in [
        ("SOW/JD number", sow), ("Job title", title), ("Job description", description),
        ("Required skills", skills), ("Experience", min_exp or max_exp or exp_text),
        ("Location", location), ("Number of openings", openings),
    ]:
        if not value:
            missing.append(key)

    filled = sum(bool(v) for v in [sow, title, description, skills, min_exp or max_exp, location, openings, acceptance])
    confidence = "high" if filled >= 6 and len(text) > 700 else "medium" if filled >= 4 else "low"

    return {
        "customer": "Bosch Global Software Technologies" if company else "",
        "req_id": sow,
        "title": title,
        "skills": skills,
        "desirable_skills": desirable_skills_text,
        "experience_years": min_exp,
        "max_experience_years": max_exp,
        "location": location,
        "openings": openings,
        "description": description,
        "project_domain": project_domain,
        "duration_months": duration,
        "grade": grade,
        "deliverables": deliverables,
        "responsibilities": responsibilities,
        "acceptance_criteria": acceptance,
        "education_experience_requirements": education_experience or exp_text,
        "confidence": confidence,
        "missing_fields": missing,
        "extraction_note": "Section-aware extraction. SOW reference is taken from the uploaded filename where available. Check the role, responsibilities, JD, education/experience and table acceptance criteria before saving. Scanned PDFs require OCR.",
        "_raw_text": text,
    }
