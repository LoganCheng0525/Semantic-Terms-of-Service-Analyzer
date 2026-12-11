"""Run the whole pipeline for one company: load -> segment -> match -> LLM.

LLM answers are cached in cache/llm_cache.json, keyed by the model and the
clause texts, so re-running (or reloading the Streamlit page) only asks the
model about clauses it has not tagged yet.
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
UNKNOWN = "Unknown"  # risk shown when the model gave no usable tag
RISK_ORDER = {"High": 0, "Medium": 1, "Low": 2, UNKNOWN: 3, None: 4}
NO_ANSWER = "Not tagged: the model gave no usable answer for this clause. Re-run to try again."
NO_QUOTA = "Not tagged: the model's daily quota ran out. Re-run later or pick another model."


def _cache_key(change: Change) -> str:
    """Hash of the model, change kind and both clause texts."""
    raw = f"{llm.MODEL}|{change.kind}|{change.old.text if change.old else ''}|{change.new.text if change.new else ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    return {}


def _save_cache(cache: dict) -> None:
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def tag_changes(changes: list[Change]) -> str | None:
    """Fill in risk and summary for every changed/added/removed clause.

    Cached answers are reused; the rest go to the model in batches of
    llm.BATCH_SIZE. Failed rows get risk "Unknown" and are not cached, so the
    next run retries them. Returns a one-line note when something went wrong.
    """
    cache = _load_cache()
    todo = []
    for change in changes:
        if change.kind == "unchanged":
            continue
        hit = cache.get(_cache_key(change))
        if hit:
            change.risk, change.summary = hit["risk"], hit["summary"]
        else:
            todo.append(change)

    note = None
    for start in range(0, len(todo), llm.BATCH_SIZE):
        batch = todo[start:start + llm.BATCH_SIZE]
        try:
            results = llm.classify_batch(batch)
        except llm.QuotaExhausted as err:
            for change in todo[start:]:
                change.risk, change.summary = UNKNOWN, NO_QUOTA
            print(f"Stopped calling {llm.MODEL}: {err}")
            return (f"{llm.MODEL} hit its usage limit, so {len(todo) - start} clauses were not tagged. "
                    "Re-run later (finished tags are saved) or pick another model in the sidebar.")
        for i, change in enumerate(batch):
            if i in results:
                change.risk, change.summary = results[i].risk, results[i].summary
                cache[_cache_key(change)] = results[i].model_dump()
            else:
                change.risk, change.summary = UNKNOWN, NO_ANSWER
        _save_cache(cache)  # save after every batch, so a crash keeps finished work
        missed = len(batch) - len(results)
        if missed:
            note = f"{llm.MODEL} gave no usable answer for some clauses; they are marked {UNKNOWN}. Re-run to retry them."
    return note


def analyze(
    company: str,
    use_llm: bool = True,
    removed_threshold: float = REMOVED_THRESHOLD,
    unchanged_threshold: float = UNCHANGED_THRESHOLD,
    include_unchanged: bool = False,
) -> tuple[list[Change], str | None]:
    """Analyze one company.

    Returns the changes sorted by risk (then by position in the document), plus a
    one-line note if the LLM step had problems (None otherwise).
    """
    old_text, new_text = load_policy_pair(company)
    old_clauses = segment(old_text, "old")
    new_clauses = segment(new_text, "new")
    changes = match_clauses(old_clauses, new_clauses, removed_threshold, unchanged_threshold)
    if not include_unchanged:
        changes = [c for c in changes if c.kind != "unchanged"]

    note = tag_changes(changes) if use_llm else None
    changes.sort(key=lambda c: (RISK_ORDER.get(c.risk, 4), (c.new or c.old).position))
    return changes, note
