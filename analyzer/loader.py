"""Load policy text from disk.

Layout: data/<company>/old.txt and data/<company>/new.txt
To support HTML later, add a function here that returns the same plain text
(or the same list of Clauses) and nothing downstream has to change.
"""
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def list_companies(data_dir: Path = DATA_DIR) -> list[str]:
    """Every folder under data/ that has both old.txt and new.txt."""
    return sorted(
        p.name for p in data_dir.iterdir()
        if p.is_dir() and (p / "old.txt").exists() and (p / "new.txt").exists()
    )


def load_policy_pair(company: str, data_dir: Path = DATA_DIR) -> tuple[str, str]:
    """Return (old_text, new_text) for one company."""
    folder = data_dir / company
    old = (folder / "old.txt").read_text(encoding="utf-8")
    new = (folder / "new.txt").read_text(encoding="utf-8")
    return old, new
