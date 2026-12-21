from pathlib import Path

path = Path("app/local_ai.py")
source = path.read_text(encoding="utf-8")

start = source.index("def _preferred_regions(")
end = source.index("\ndef _years(", start)

replacement = r'''
def _find_regions(text: str, start_patterns: list[str],
                  end_patterns: list[str]) -> list[tuple[int, int]]:
    """Find document regions beginning at a section marker."""
    starts = []
    ends = []

    for pattern in start_patterns:
        starts.extend(m.start() for m in re.finditer(pattern, text, re.I))

    for pattern in end_patterns:
        ends.extend(m.start() for m in re.finditer(pattern, text, re.I))

    regions = []
    for start in sorted(set(starts)):
        later_ends = [pos for pos in ends if pos > start]
        end = min(later_ends) if later_ends else len(text)
        regions.append((start, end))

    return regions


def _preferred_regions(text: str) -> list[tuple[int, int]]:
    preferred_markers = [
        r"\bpreferred\b",
        r"\bdesirable\b",
        r"\bnice to have\b",
        r"\badded advantage\b",
        r"\bgood to have\b",
    ]

    next_section_markers = [
        r"\bkey responsibilities\b",
        r"\bqualifications\b",
        r"\bmandatory\b",
        r"\brequired skills\b",
        r"\bmust have\b",
        r"\bjob description\b",
    ]

    return _find_regions(text, preferred_markers, next_section_markers)


def _mandatory_regions(text: str) -> list[tuple[int, int]]:
    mandatory_markers = [
        r"\bkey responsibilities\b",
        r"\bqualifications\b",
        r"\brequired skills\b",
        r"\bmandatory requirements\b",
        r"\bmust have\b",
    ]

    return _find_regions(
        text,
        mandatory_markers,
        [
            r"\bpreferred\b",
            r"\bdesirable\b",
            r"\bnice to have\b",
            r"\badded advantage\b",
            r"\bgood to have\b",
        ],
    )


def _inside_regions(pos: int, regions: list[tuple[int, int]]) -> bool:
    return any(start <= pos < end for start, end in regions)


def _importance(text: str, pos: int) -> str:
    mandatory = _mandatory_regions(text)
    preferred = _preferred_regions(text)

    if _inside_regions(pos, mandatory):
        return "Mandatory"

    if _inside_regions(pos, preferred):
        return "Desirable"

    return "Mandatory"


def _evidence(text: str, match: re.Match) -> str:
    # Return the local sentence containing the matched skill.
    left_candidates = [
        text.rfind(".", 0, match.start()),
        text.rfind(";", 0, match.start()),
        text.rfind("\n", 0, match.start()),
    ]
    a = max(left_candidates) + 1

    right_candidates = [
        pos for pos in (
            text.find(".", match.end()),
            text.find(";", match.end()),
            text.find("\n", match.end()),
        )
        if pos >= 0
    ]
    b = min(right_candidates) + 1 if right_candidates else min(len(text), match.end() + 120)

    evidence = re.sub(r"\s+", " ", text[a:b]).strip()
    return evidence[:260]


def _rule_skills(text: str) -> list[dict[str, Any]]:
    out = []

    mandatory_regions = _mandatory_regions(text)
    preferred_regions = _preferred_regions(text)

    for name, patterns, category in SKILL_TERMS:
        matches = []

        # Collect every occurrence instead of stopping at the first one.
        for pattern in patterns:
            matches.extend(re.finditer(pattern, text, re.I))

        if not matches:
            continue

        # Remove overlapping/duplicate matches.
        unique = {}
        for match in matches:
            unique[(match.start(), match.end())] = match

        matches = sorted(unique.values(), key=lambda m: m.start())

        mandatory_matches = [
            m for m in matches
            if _inside_regions(m.start(), mandatory_regions)
        ]

        preferred_matches = [
            m for m in matches
            if _inside_regions(m.start(), preferred_regions)
        ]

        # Actual required-section evidence takes priority over the
        # introductory skill summary and Preferred-section mentions.
        if mandatory_matches:
            selected = mandatory_matches[0]
            importance = "Mandatory"
        elif preferred_matches:
            selected = preferred_matches[0]
            importance = "Desirable"
        else:
            selected = matches[0]
            importance = "Mandatory"

        out.append({
            "skill_name": name,
            "category": category,
            "importance": importance,
            "source_evidence": _evidence(text, selected),
        })

    return out
'''

source = source[:start] + replacement + source[end:]
path.write_text(source, encoding="utf-8")

print("SUCCESS: Section-aware skill extraction functions updated.")
