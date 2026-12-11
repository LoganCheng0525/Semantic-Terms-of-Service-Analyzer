# Implementation

This document describes how the analyzer turns two versions of a policy into a ranked list of risky changes.

## Data flow

```
data/<company>/old.txt ─┐
                        ├─ loader ─ segment ─ match ─ llm ─ pipeline (sort, cache) ─ app.py (Streamlit)
data/<company>/new.txt ─┘
```

Every step passes the same two data shapes, defined in `analyzer/clause.py`, so a step can be swapped out without touching the others.

`Clause` is one rule in a policy, usually one paragraph. It has an `id` such as `old-12` or `new-3`, the `text`, the `section` heading it sits under (or none), and its `position` in the document.

`Change` is one result row. It has a `kind` (changed, added, removed or unchanged), the `old` and `new` clause (either can be empty), the cosine `similarity` of the pair, and the `risk` and `summary` filled in by the LLM step.

## Modules

`data/fetch_policies.py` builds the dataset. It downloads Wayback Machine snapshots in their original HTML, walks the page, drops navigation, headers, footers, scripts and forms, and writes each paragraph, list item or heading as a block separated by a blank line. Per-company start and stop text trims anything before the policy title and after its last section. Snapshot links are in `data/SOURCES.md`.

`analyzer/loader.py` lists every folder under `data/` that has both `old.txt` and `new.txt`, and reads the pair as UTF-8 text.

`analyzer/segment.py` splits the text on blank lines, so each paragraph becomes one clause, and line breaks inside a paragraph are collapsed. A one-line paragraph of at most 80 characters with no ending punctuation is treated as a section heading instead of a clause, and it is attached to the clauses that follow. This also filters out short fragments such as table-of-contents entries and button labels.

`analyzer/match.py` embeds every clause with the SentenceTransformers model `all-MiniLM-L6-v2` (normalized vectors, so a dot product is cosine similarity) and builds the full old × new similarity matrix. Pairs are chosen greedily from the highest score down, and each clause is used at most once. A pair scoring 0.95 or more is unchanged. A pair from 0.6 up to 0.95 is changed. An old clause with no partner of at least 0.6 is removed, and a new clause left without a partner is added.

`analyzer/llm.py` tags changes through LiteLLM, so the provider is chosen with the `LLM_MODEL` environment variable (default `gemini/gemini-3.8-flash`). To stay within free-tier request limits, changes are sent in batches (40 per request by default, set with `LLM_BATCH_SIZE`): each change in the prompt gets a number, its type, section, and old and new text. The system prompt defines the three risk levels with examples. High means the change takes away a user right or adds real exposure, such as arbitration, data selling or sharing, new rights over user content, broader collection, longer retention, or shifted liability. Medium means a meaningful change that does not clearly remove a right, such as new internal data uses, notice periods, fees, termination rules or governing law. Low means wording, formatting, contact details or changes that favor the user. The model must reply with only a JSON array of `{"id": <number>, "risk": "High" | "Medium" | "Low", "summary": "<one sentence>"}`, one per change. The reply is parsed leniently (code fences and extra words are ignored) and each item is validated with Pydantic, so one bad item does not spoil the rest of the batch. LiteLLM's own retries are turned off. A per-minute rate limit waits 30 seconds and tries again (up to 3 attempts). A daily quota error raises `QuotaExhausted` at once, so a used-up quota is not called again and again.

`analyzer/pipeline.py` runs load, segment, match and the LLM step for one company, hides unchanged pairs by default, and sorts the result by risk (High, Medium, Low, then Unknown) and then by position in the document. LLM answers are cached in `cache/llm_cache.json`, keyed by a hash of the model name, change kind and both clause texts. Only clauses missing from the cache are sent to the model, and the cache is saved after each batch. A clause the model skipped or answered badly, or any clause left when the daily quota ran out, gets risk `Unknown` with a "not tagged" summary and is not cached, so the next run retries just those. `analyze` returns the changes together with a one-line note describing any such problem.

`app.py` is the Streamlit interface. The sidebar picks the company, the two similarity thresholds, whether to show unchanged clauses, and the LLM model. If the LLM step had problems, a warning with a "Retry untagged clauses" button appears at the top. The page shows counts per change type, a table sorted by risk, and an expandable side-by-side view of the old and new text for every change.

`evaluate.py` exports up to 50 results spread across companies to `eval/to_label.csv` for hand labeling (is the pairing right, is the risk tag right), and then scores the labeled file as alignment accuracy and risk-tag accuracy.

## Why these choices

Splitting on blank lines is simple and matches how policies are written, one idea per paragraph. `all-MiniLM-L6-v2` is small and fast on a laptop CPU and good enough at sentence-level meaning. Greedy one-to-one matching avoids pairing several new clauses with the same old clause. The 0.6 and 0.95 thresholds were picked by inspecting a few examples, and they can be changed live in the sidebar. Asking for a fixed JSON format with written risk definitions keeps the tags consistent across clauses and providers.

## Known limitations

A clause that is split into two paragraphs or merged with another one in the new version can only be paired with one of them, so the rest shows up as added or removed. Greedy matching is not globally optimal. Because headings are detected by a simple rule, an unusual heading can end up as a clause or a short sentence as a heading. The model judges each change on its own, so it can miss a change whose effect depends on another section; batching also means one very long batch could make a model skip items, which then show as Unknown. Risk tags come from an LLM and can be wrong or vary between providers, which is why they are evaluated by hand. The data covers only four companies and one pair of dates each.

The hand-checked evaluation (81.2% alignment and 77.1% risk tag accuracy on 48 results) and the error patterns it showed, together with ideas for future work, are in the README under "Evaluation" and "Limitations and future work".
