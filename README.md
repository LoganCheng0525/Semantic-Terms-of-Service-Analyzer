# Semantic Terms of Service Analyzer

CS410 project. Compares an old and a new version of a Terms of Service or Privacy Policy, matches clauses by meaning (even when rewritten), and uses an LLM to tag each change High, Medium or Low risk with a one-sentence plain-English summary.

## How it works

Each policy is split into clauses (one per paragraph), old and new clauses are paired by meaning with sentence embeddings, and the changed, added and removed clauses are sent to an LLM in batches, which returns a High/Medium/Low risk tag and a one-sentence summary. The Streamlit app shows the results sorted by risk. The code is in `analyzer/` (loader, segment, match, llm, pipeline) plus `app.py`. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full implementation: data flow, each module, the thresholds, the LLM prompt and known limitations.

## Setup on Windows (VS Code)

Install [Python 3.11](https://www.python.org/downloads/) (tick "Add python.exe to PATH") and [Git](https://git-scm.com/download/win). Then in a VS Code terminal (PowerShell):

```powershell
git clone https://github.com/LoganCheng0525/Semantic-Terms-of-Service-Analyzer.git
cd Semantic-Terms-of-Service-Analyzer
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again. The first run downloads the embedding model (about 90 MB).

### Choose an LLM and set its key

The LLM step goes through LiteLLM, so you can use any provider. Pick the model with `LLM_MODEL` in LiteLLM's `provider/model` form and set that provider's key. The default is `gemini/gemini-3.8-flash`, which has a free tier.

| Provider | `LLM_MODEL` example | Key variable |
|---|---|---|
| Google Gemini (free tier) | `gemini/gemini-3.8-flash` (default) | `GEMINI_API_KEY` |
| OpenAI | `openai/gpt-5` | `OPENAI_API_KEY` |
| Ollama (local, free) | `ollama/llama3` | none |

For Gemini, get a free key at [Google AI Studio](https://aistudio.google.com/apikey) (sign in with a Google account, click "Create API key"; no credit card needed). Then, for the current terminal only:

```powershell
$env:GEMINI_API_KEY = "your-key-here"
```

To keep it for every new terminal: `setx GEMINI_API_KEY "your-key-here"`, then open a new terminal. To use another provider, also set the model, for example `$env:LLM_MODEL = "openai/gpt-5"` plus `$env:OPENAI_API_KEY = "..."`. You can also type a different model in the app's sidebar (its key must already be set when you start the app).

Without a key the app still runs and shows the matching, just without risk tags.

Free tiers have small limits (the free `gemini-3.8-flash` tier allows about 20 requests per day). To fit, clauses are sent in batches of 40 per request (change it with `$env:LLM_BATCH_SIZE`), so a whole policy takes only a few requests, and answers are cached in `cache/llm_cache.json` so a re-run only asks about clauses that are not tagged yet. A per-minute limit makes the app wait 30 seconds and try again. When the daily limit runs out, the app stops calling the model, shows a warning, and marks the remaining rows `Unknown` (sorted last). Click "Retry untagged clauses" later, or type another model in the sidebar: each Gemini model has its own daily limit (current limits at [ai.dev/rate-limit](https://ai.dev/rate-limit)), and a local Ollama model has none.

## Run

```powershell
streamlit run app.py
```

It opens in your browser. Run the tests with `pytest`.

## Data

`data/` holds four real policy pairs: the X (Twitter), Reddit and Google privacy policies and the Zoom terms of service. Each company folder has `old.txt` (Wayback Machine snapshot from about 31 Dec 2022) and `new.txt` (snapshot from about 1 Dec 2026). The exact snapshot links and dates are in [data/SOURCES.md](data/SOURCES.md).

The files were produced by `data/fetch_policies.py`, which downloads each snapshot, removes menus, footers and language lists, and writes one paragraph, list item or heading per block with a blank line between blocks. To download them again, run:

```powershell
python data/fetch_policies.py          # all companies
python data/fetch_policies.py zoom     # just one
```

To add another company, add an entry to `POLICIES` in that script (snapshot timestamps, URL, and the text where the policy starts and stops), or create `data/<company>/old.txt` and `new.txt` by hand with a blank line between paragraphs. Any folder with both files shows up in the app.

## Evaluation

```powershell
python evaluate.py export
```

This writes `eval/to_label.csv` with up to 50 rows spread across companies. Fill in `match_correct` (Y/N: is the pairing right?) and `risk_correct` (Y/N: do you agree with the risk tag?), save it as `eval/labels.csv`, then run:

```powershell
python evaluate.py score
```

It prints alignment accuracy and risk tag accuracy as percentages.

### Results

`eval/labels.csv` holds 48 results hand-checked across all four companies (google, reddit, x and zoom), using the default thresholds (0.6 and 0.95).

| Metric | Correct | Accuracy |
|---|---|---|
| Alignment (pairing, or added/removed, is right) | 39 / 48 | 81.2% |
| Risk tag (agree with High/Medium/Low) | 37 / 48 | 77.1% |

Run `python evaluate.py score` to reproduce these numbers from the labeled file.

## Limitations and future work

Most alignment errors come from heavy rewrites: when a clause is reworded a lot, its true partner can score only 0.6 to 0.75, and a different clause on a similar topic sometimes wins the greedy pairing. Lists split into one block per item are also a problem: short list fragments, such as the items of Zoom's liability caps, often find no partner and show up as added or removed. On the LLM side, the model tends to overrate risk, tagging wording changes as Medium or Medium changes as High. More limitations are listed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#known-limitations).

Possible next steps are merging list fragments into the paragraph they belong to before matching, adding a BM25 keyword score to settle borderline pairs in the 0.6 to 0.75 range, giving the LLM a few labeled examples of each risk level (few-shot prompting) to calibrate its tags, and parsing policy HTML directly so headings and lists come from the page structure instead of plain-text rules.
