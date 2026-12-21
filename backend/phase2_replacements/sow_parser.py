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
    """Read DOCX paragraphs and nested tables in document order as far as python-docx permits."""
    from docx import Document
    doc = Document(str(path))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]

    def walk_table(table):
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    if para.text.strip():
                        parts.append(para.text)
                for nested in cell.tables:
                    walk_table(nested)

    for table in doc.tables:
        walk_table(table)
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
    # Typical customer naming: SOW_JD_6520_2026_11187.pdf / ...docx
    m = re.search(r"(SOW[_ -]?JD[_ -]?\d{3,}[_ -]?\d{4}[_ -]?\d+)", Path(filename).name, re.I)
    if m:
        return re.sub(r"[ -]+", "_", m.group(1)).upper()
    m = re.search(r"(SOW[_ -]?\d[\w-]*)", Path(filename).stem, re.I)
    return re.sub(r"[ -]+", "_", m.group(1)).upper() if m else ""

def _lines(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]

def _find_heading(lines: list[str], patterns: Iterable[str]):
    for i, line in enumerate(lines):
        # Ignore table-of-contents entries with dotted leaders and page numbers.
        if re.search(r"\.{3,}\s*\d+\s*$", line):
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
    # Prefer explicit education/work experience section, then required/preferred experience.
    patterns = [
        r"(?:Education\s+and\s+Work\s+Experience\s+Requirements?|Education\s*/\s*Work\s+Experience)\s*:?\s*([^\n]{0,500})",
        r"(?:Preferred\s+Experience|Required\s+Experience|Experience\s+Requirements?)\s*:?\s*([^\n]{0,300})",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            snippet = m.group(1)
            # include following short lines if first line is just a label
            if len(snippet.strip()) < 5:
                pos = m.end()
                snippet = text[pos:pos+500]
            nums = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", snippet, re.I)
            if nums:
                return int(float(nums.group(1))), int(float(nums.group(2))), _clean(snippet)
            one = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", snippet, re.I)
            if one:
                val = int(float(one.group(1)))
                return val, 0, _clean(snippet)
    # Search whole doc only for an explicit range, not arbitrary dates/counts.
    m = re.search(r"(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|relevant experience)", text, re.I)
    if m:
        return int(m.group(1)), int(m.group(2)), _clean(m.group(0))
    return 0, 0, ""

def _role_title(text: str, filename: str) -> str:
    lines = _lines(text)
    # Explicit role heading in the Scope of Work section.
    for i, line in enumerate(lines):
        if re.fullmatch(r"(?:1\.2\s+)?Scope of Work", line, re.I):
            for candidate in lines[i+1:i+5]:
                if re.search(r"describes the scope|this document", candidate, re.I):
                    continue
                if len(candidate) <= 150 and not re.search(r"^(?:MS/|Location:|Business Model:)", candidate, re.I):
                    if re.search(r"Engineer|Developer|Administrator|Testing|Integration|Software|Cloud|Linux|AUTOSAR|Azure", candidate, re.I):
                        return _clean(candidate)
    # Explicit role phrases inside project narrative.
    m = re.search(r"role\s*\(([^)]+)\)", text, re.I)
    if m:
        return _clean(m.group(1))
    m = re.search(r"\b(Software Engineer\s*[–-]\s*[^\n|]{4,120})", text, re.I)
    if m:
        return _clean(m.group(1))
    # Cover page description is often a short, reliable role label.
    m = re.search(r"\bDescription\s+([A-Za-z][A-Za-z0-9 _/&().-]{3,100}?)(?=\s{2,}|\b(?:Currency|INR|Location/Plant|Company)\b|\n)", text, re.I)
    if m:
        candidate = _clean(m.group(1))
        if candidate.lower() not in {"description"}:
            return candidate
    # Filename fallback for documents where role is only in the file name.
    stem = Path(filename).stem
    stem = re.sub(r"SOW[_ -]?JD[_ -]?\d+[_ -]?\d{4}[_ -]?\d+", "", stem, flags=re.I)
    stem = re.sub(r"QST[_ -]?SOW[_ -]?", "", stem, flags=re.I)
    stem = re.sub(r"[_-]+", " ", stem).strip()
    stem = re.sub(r"\s+(?:ENE|ECO|VD|XC)\s*$", "", stem, flags=re.I)
    return stem[:120]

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

def _extract_skills(text: str) -> str:
    # Restrict skill matching to role-relevant content, not contact names / footer / full contract boilerplate.
    relevant = " ".join(filter(None, [
        _section(text, [r"Technical Skills", r"Required Skills", r"Skill set", r"Skillset"], [
            r"^\s*Preferred Experience", r"^\s*Qualifications", r"^\s*Additional Information",
            r"^\s*Project Activities", r"^\s*Resource Plan",
            r"^\s*3\s+Requirements", r"^\s*2\s+References",
        ], 5000),
        _section(text, [r"Scope of Work"], [
            r"^\s*2\s+References", r"^\s*3\s+Requirements", r"^\s*Project Activities",
            r"^\s*Resource Plan", r"^\s*Project Deliverables",
        ], 3000),
    ]))
    if not relevant:
        relevant = text[:8000]
    found = []
    for skill in sorted(SKILL_TERMS, key=len, reverse=True):
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(skill) + r"(?![A-Za-z0-9])", relevant, re.I):
            if skill.casefold() not in {x.casefold() for x in found}:
                found.append(skill)
    return ", ".join(found)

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
        r"^\s*Project Activities", r"^\s*Resource Plan",
        r"^\s*Project Deliverables", r"^\s*Key Performance Indicator",
        r"^\s*Out of Scope",
    ], 5000)

    responsibilities = _section(text, [
        r"Roles and responsibilities", r"Responsibilities", r"Key Responsibilities",
        r"Project Activities and Milestone", r"Work package\s*\(list of tasks\)",
    ], [
        r"^\s*Qualifications\b", r"^\s*Preferred Experience\b",
        r"^\s*Required Experience\b", r"^\s*Additional Information\b",
        r"^\s*Education and Work Experience\b", r"^\s*Education\s*/\s*Work Experience\b",
        r"^\s*Resource Plan", r"^\s*Project Deliverables",
        r"^\s*Key Performance Indicator", r"^\s*Out of Scope",
    ], 5000)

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
    skills = _extract_skills(text)

    location = ""
    m = re.search(r"Location/Plant\s+(.+?)(?=\s{2,}(?:Outsourcing|Currency|Company|Department)|\n)", text, re.I)
    if m:
        location = _clean(m.group(1))
    if not location:
        m = re.search(r"\bLocation\s*:\s*([A-Za-z0-9 ,()/.-]{2,100})", text, re.I)
        if m:
            location = _clean(m.group(1).split("|")[0])

    openings = 0
    for pat in [
        r"No\.?\s*of\s*Resource\s+(\d+)",
        r"No\.?\s*of\s*\n?\s*Resource\s+(\d+)",
        r"Grade\s*[0-9A-Za-z]+\s+(\d+)\s+\d+\s+MON",
    ]:
        m = re.search(pat, text, re.I)
        if m:
            openings = int(m.group(1)); break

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
        "experience_years": min_exp,
        "max_experience_years": max_exp,
        "location": location,
        "openings": openings or 1,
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
