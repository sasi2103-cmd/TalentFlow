"""Normalise skill-priority labels in job descriptions.

Real-world JDs (especially text pasted into an Excel/CSV cell) rarely put each
heading on its own line, and they use many names for the same idea::

    Primary skills: C, AUTOSAR, CAN. Secondary skills: Embedded Linux, Python.
    Must have: Java, Spring Boot | Good to have: Kafka, AWS

The analyzer and the matcher both rely on *canonical* headings that start a
line (``Mandatory Skills:`` / ``Preferred Skills:``).  This module rewrites the
many accepted spellings - inline or not - into those two headings so every
downstream component sees the same, explicit priorities.

The function is conservative: it only rewrites a label when it is followed by a
``:`` (or a spaced dash), so ordinary prose such as "primary responsibility" or
"required experience" is never touched, and it never changes the stored JD text -
callers apply it to a working copy used for analysis/scoring only.
"""
from __future__ import annotations

import re

MANDATORY_HEADING = "Mandatory Skills"
PREFERRED_HEADING = "Preferred Skills"
NEUTRAL_HEADING = "Job Description"  # recognised as a section terminator downstream

# NOTE: "preferred qualifications" is deliberately NOT here - the analyzer treats
# that as an education/qualification heading, not a skill list.
_MANDATORY_LABELS = (
    r"mandatory(?:\s+technical)?(?:\s+skills?|\s+skill\s*set|\s+requirements?)?",
    r"must[\s-]*haves?(?:\s+technical)?(?:\s+skills?|\s+requirements?)?",
    r"primary(?:\s+technical)?(?:\s+skills?|\s+skill\s*set)?",
    r"key\s+(?:technical\s+)?skills?",
    r"core\s+(?:technical\s+)?skills?",
    r"essential(?:\s+technical)?(?:\s+skills?|\s+requirements?)?",
    r"required(?:\s+technical)?\s+skills?",
    r"skills?\s+required",
)
_PREFERRED_LABELS = (
    r"preferred(?:\s+technical)?(?:\s+skills?|\s+requirements?)?",
    r"secondary(?:\s+technical)?(?:\s+skills?|\s+skill\s*set)?",
    r"good[\s-]*to[\s-]*have(?:\s+technical)?(?:\s+skills?|\s+requirements?)?",
    r"nice[\s-]*to[\s-]*have(?:\s+skills?)?",
    r"desirable(?:\s+skills?)?",
    r"optional(?:\s+skills?)?",
    r"added\s+advantage(?:\s+skills?)?",
    r"bonus(?:\s+skills?)?",
    r"plus\s+points?",
)

_DELIM = r"(?::|：|\s[-–—]\s)"
_LABEL_RE = re.compile(
    r"(?P<pre>^[ \t\-*•\u2022]*|[\n.;|][ \t\-*•\u2022]*)"
    r"(?P<label>(?P<must>" + "|".join(_MANDATORY_LABELS) + r")|(?P<pref>" + "|".join(_PREFERRED_LABELS) + r"))"
    r"\s*" + _DELIM + r"[ \t]*",
    re.I | re.M,
)

# A sentence boundary inside a labelled list: ". Work on ..." / ". The role ..."
_SENTENCE_TAIL = re.compile(
    r"(?<![A-Za-z]\.[A-Za-z])(?<!\be\.g)(?<!\bi\.e)(?<=[A-Za-z0-9)\]])\.\s+(?=[A-Z][a-z]+\s+[a-z]|\d)"
)


def _split_sentence_tail(rest: str) -> tuple[str, str]:
    match = _SENTENCE_TAIL.search(rest)
    if not match:
        return rest, ""
    return rest[: match.start() + 1], rest[match.end():]


def normalize_priority_labels(text: str | None) -> str:
    """Return ``text`` with priority labels rewritten to canonical line-start headings."""
    source = str(text or "")
    if not source or not _LABEL_RE.search(source):
        return source

    def repl(match: re.Match[str]) -> str:
        heading = MANDATORY_HEADING if match.group("must") else PREFERRED_HEADING
        delim = match.group("pre").strip(" \t-*•\u2022")
        if delim in {".", ";"}:
            # Keep sentence punctuation on the previous line; start the heading fresh.
            return f"{delim}\n{heading}: "
        if delim in {"\n", "|"}:  # a '|' column separator is dropped, not kept
            return f"\n{heading}: "
        return f"{heading}: "

    rewritten = _LABEL_RE.sub(repl, source)

    # Terminate each labelled list at the end of its sentence so trailing prose
    # ("... Python scripting. Work on ADAS ECU software.") is not read as skills.
    out: list[str] = []
    for line in rewritten.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith((f"{MANDATORY_HEADING}:", f"{PREFERRED_HEADING}:")):
            head, _, rest = stripped.partition(":")
            kept, tail = _split_sentence_tail(rest)
            out.append(f"{head}:{kept}")
            if tail.strip():
                out.append(f"{NEUTRAL_HEADING}:")
                out.append(tail.strip())
        else:
            out.append(line)
    return "\n".join(out)
