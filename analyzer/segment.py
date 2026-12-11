"""Split raw policy text into clauses.

Rule: paragraphs are separated by blank lines, and each paragraph is one clause.
A short one-line paragraph with no ending punctuation (like "Data Sharing" or
"5. Dispute Resolution") is treated as a section heading instead of a clause,
and is attached to the clauses that follow it.
"""
import re

from .clause import Clause

MAX_HEADING_CHARS = 80


def _is_heading(paragraph: str) -> bool:
    """A single short line without ending punctuation."""
    return (
        "\n" not in paragraph
        and len(paragraph) <= MAX_HEADING_CHARS
        and not paragraph.endswith((".", ";", ":", ",", "?", "!"))
    )


def segment(text: str, prefix: str) -> list[Clause]:
    """Turn text into a list of Clauses with ids like "<prefix>-0", "<prefix>-1"..."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text.replace("\r\n", "\n"))]
    clauses: list[Clause] = []
    section = None
    for p in paragraphs:
        if not p:
            continue
        if _is_heading(p):
            section = p.lstrip("#").strip()
            continue
        text_one_line = " ".join(p.split())  # collapse line wraps inside a paragraph
        n = len(clauses)
        clauses.append(Clause(id=f"{prefix}-{n}", text=text_one_line, section=section, position=n))
    return clauses
