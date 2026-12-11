"""The data shapes every step of the pipeline passes around."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Clause:
    """One self-contained rule in a policy, usually one paragraph."""
    id: str                        # e.g. "old-12" or "new-3"
    text: str                      # the clause text
    section: Optional[str] = None  # heading it sits under, e.g. "Data Sharing" (may be None)
    position: int = 0              # order in the document, starting at 0


@dataclass
class Change:
    """One result row: how an old clause relates to a new one."""
    kind: str                      # "changed", "added", "removed" or "unchanged"
    old: Optional[Clause]          # None when the clause was added
    new: Optional[Clause]          # None when the clause was removed
    similarity: float = 0.0        # cosine similarity of the pair (0 for added/removed)
    risk: Optional[str] = None     # "High", "Medium", "Low", or "Unknown" if the LLM step failed
    summary: Optional[str] = None  # one-sentence plain-English summary (LLM step)
