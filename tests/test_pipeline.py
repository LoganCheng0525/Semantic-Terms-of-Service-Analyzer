"""Quick checks that run without downloading the embedding model or calling an LLM.
Run with:  pytest
"""
import re

import numpy as np

from analyzer.match import match_clauses
from analyzer.segment import segment


def fake_embed(texts):
    """Bag-of-words vectors: good enough to test the pairing logic offline."""
    vocab = sorted({w for t in texts for w in re.findall(r"\w+", t.lower())} | {"__"})
    vecs = np.array([[t.lower().count(w) for w in vocab] for t in texts], dtype=float)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True).clip(min=1e-9)


def test_segment_headings_and_clauses():
    text = "Data Sharing\n\nWe share data with partners.\nThis line wraps.\n\nWe sell nothing."
    clauses = segment(text, "old")
    assert [c.id for c in clauses] == ["old-0", "old-1"]
    assert clauses[0].text == "We share data with partners. This line wraps."
    assert all(c.section == "Data Sharing" for c in clauses)


def test_match_kinds():
    old = segment("We keep your data for 30 days.\n\nYou can sue us in court.", "old")
    new = segment("We keep your data for 30 days.\n\nCompletely different text about cookies and pixels.", "new")
    kinds = sorted(c.kind for c in match_clauses(old, new, embed_fn=fake_embed))
    assert kinds == ["added", "removed", "unchanged"]
