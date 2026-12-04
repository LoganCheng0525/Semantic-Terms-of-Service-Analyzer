"""Run the whole pipeline for one company: load -> segment -> match -> LLM.

LLM answers are cached in cache/llm_cache.json, keyed by the clause texts,
so re-running (or reloading the Streamlit page) does not pay for the same call twice.
"""
import hashlib
import json
from pathlib import Path

from . import llm
from .clause import Change
from .loader import load_policy_pair
from .match import REMOVED_THRESHOLD, UNCHANGED_THRESHOLD, match_clauses
from .segment import segment

CACHE_FILE = Path(__file__).resolve().parent.parent / "cache" / "llm_cache.json"
RISK_ORDER = {"High": 0, "Medium": 1, "Low": 2, None: 3}


def _cache_key(change: Change) -> str:
    raw = f"{llm.MODEL}|{change.kind}|{change.old.text if change.old else ''}|{change.new.text if change.new else ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    return {}


def _save_cache(cache: dict) -> None:
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def analyze(
    company: str,
    use_llm: bool = True,
    removed_threshold: float = REMOVED_THRESHOLD,
    unchanged_threshold: float = UNCHANGED_THRESHOLD,
    include_unchanged: bool = False,
) -> list[Change]:
    old_text, new_text = load_policy_pair(company)
    old_clauses = segment(old_text, "old")
    new_clauses = segment(new_text, "new")
    changes = match_clauses(old_clauses, new_clauses, removed_threshold, unchanged_threshold)
    if not include_unchanged:
        changes = [c for c in changes if c.kind != "unchanged"]

    if use_llm:
        cache = _load_cache()
        for change in changes:
            if change.kind == "unchanged":
                continue
            key = _cache_key(change)
            if key not in cache:
                result = llm.classify_change(change)
                cache[key] = result.model_dump()
                _save_cache(cache)  # save as we go, so a crash keeps finished work
            change.risk = cache[key]["risk"]
            change.summary = cache[key]["summary"]

    changes.sort(key=lambda c: (RISK_ORDER.get(c.risk, 3), (c.new or c.old).position))
    return changes
