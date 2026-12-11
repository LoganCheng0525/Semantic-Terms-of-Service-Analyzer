"""Pair old clauses with new clauses by meaning.

Each clause is embedded with SentenceTransformers, then we compare every old
clause with every new clause using cosine similarity. Pairs are picked greedily,
best score first, so each clause is used at most once.

  similarity >= UNCHANGED_THRESHOLD  -> "unchanged" (skipped later)
  similarity >= REMOVED_THRESHOLD    -> "changed"
  old clause with no good partner    -> "removed"
  new clause with no partner         -> "added"

To add BM25 later, compute a second score matrix here and blend it into `sim`.
"""
from typing import Callable, Optional

import numpy as np

from .clause import Change, Clause

MODEL_NAME = "all-MiniLM-L6-v2"
REMOVED_THRESHOLD = 0.6
UNCHANGED_THRESHOLD = 0.95

_model = None


def embed(texts: list[str]) -> np.ndarray:
    """Return one normalized embedding row per text."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer  # slow import, so do it lazily
        _model = SentenceTransformer(MODEL_NAME)
    return _model.encode(texts, normalize_embeddings=True)


def match_clauses(
    old: list[Clause],
    new: list[Clause],
    removed_threshold: float = REMOVED_THRESHOLD,
    unchanged_threshold: float = UNCHANGED_THRESHOLD,
    embed_fn: Optional[Callable[[list[str]], np.ndarray]] = None,
) -> list[Change]:
    """Pair old and new clauses and label each result changed, unchanged, added or removed.

    `embed_fn` replaces the embedding model (the tests pass a simple offline one).
    """
    embed_fn = embed_fn or embed
    if not old or not new:
        return [Change("removed", c, None) for c in old] + [Change("added", None, c) for c in new]

    vecs = embed_fn([c.text for c in old] + [c.text for c in new])  # one call for both
    old_vecs, new_vecs = vecs[: len(old)], vecs[len(old):]
    sim = old_vecs @ new_vecs.T  # cosine similarity, since vectors are normalized

    # Greedy one-to-one pairing, highest similarity first.
    order = np.dstack(np.unravel_index(np.argsort(-sim, axis=None), sim.shape))[0]
    used_old, used_new = set(), set()
    changes: list[Change] = []
    for i, j in order:
        score = float(sim[i, j])
        if score < removed_threshold:
            break
        if i in used_old or j in used_new:
            continue
        used_old.add(i)
        used_new.add(j)
        kind = "unchanged" if score >= unchanged_threshold else "changed"
        changes.append(Change(kind, old[i], new[j], similarity=score))

    changes += [Change("removed", c, None) for i, c in enumerate(old) if i not in used_old]
    changes += [Change("added", None, c) for j, c in enumerate(new) if j not in used_new]
    return changes
