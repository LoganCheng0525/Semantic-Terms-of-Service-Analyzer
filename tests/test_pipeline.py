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


def _fake_response(content):
    from types import SimpleNamespace

    msg = SimpleNamespace(content=content)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _three_changes():
    from analyzer.clause import Change

    old = segment("We keep data.\n\nYou can sue us.", "old")
    new = segment("We store data.\n\nWe sell data.", "new")
    return [
        Change(kind="changed", old=old[0], new=new[0], similarity=0.8),
        Change(kind="added", old=None, new=new[1]),
        Change(kind="removed", old=old[1], new=None),
    ]


def test_parse_batch_response():
    from analyzer.llm import parse_batch_response

    reply = '```json\n[{"id": 1, "risk": "high", "summary": "Adds arbitration."},\n' \
            ' {"id": "2", "risk": "Extreme", "summary": "x"}, {"id": 9, "risk": "Low", "summary": "y"}]\n```'
    results = parse_batch_response(reply, count=3)
    assert list(results) == [1]  # 2 has a bad risk, 9 is out of range
    assert results[1].risk == "High" and results[1].summary == "Adds arbitration."
    assert parse_batch_response("sorry, I can't help", 3) == {}


def test_batching_cache_and_unknown(monkeypatch, tmp_path):
    """One request covers many clauses, cached answers are reused, missing ones become Unknown."""
    import litellm

    from analyzer import pipeline

    monkeypatch.setattr(pipeline, "CACHE_FILE", tmp_path / "cache.json")
    calls = []

    def fake_completion(**kwargs):
        calls.append(kwargs["messages"][1]["content"])
        if len(calls) == 1:  # first run: answers only changes 1 and 3
            return _fake_response('[{"id": 1, "risk": "Low", "summary": "Wording."},'
                                  ' {"id": 3, "risk": "High", "summary": "Right to sue removed."}]')
        return _fake_response('[{"id": 1, "risk": "High", "summary": "Data is now sold."}]')

    monkeypatch.setattr(litellm, "completion", fake_completion)
    changes = _three_changes()
    note = pipeline.tag_changes(changes)
    assert len(calls) == 1  # all three clauses in one request
    assert [c.risk for c in changes] == ["Low", pipeline.UNKNOWN, "High"]
    assert note

    changes = _three_changes()
    assert pipeline.tag_changes(changes) is None
    assert len(calls) == 2 and "We sell data." in calls[1] and "You can sue us." not in calls[1]
    assert [c.risk for c in changes] == ["Low", "High", "High"]


def test_daily_quota_stops_calls(monkeypatch, tmp_path):
    """A daily-quota 429 stops the run after one call and marks the rest Unknown."""
    import litellm

    from analyzer import llm, pipeline

    monkeypatch.setattr(pipeline, "CACHE_FILE", tmp_path / "cache.json")
    monkeypatch.setattr(llm, "BATCH_SIZE", 1)
    calls = []

    def fake_completion(**kwargs):
        calls.append(1)
        raise litellm.RateLimitError(
            message="Quota exceeded: generate content requests per day limit exceeded on Free Tier",
            llm_provider="gemini", model="gemini-3.8-flash")

    monkeypatch.setattr(litellm, "completion", fake_completion)
    changes = _three_changes()
    note = pipeline.tag_changes(changes)
    assert len(calls) == 1
    assert all(c.risk == pipeline.UNKNOWN for c in changes)
    assert "limit" in note
