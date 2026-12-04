# Semantic Terms of Service Analyzer

CS410 project. Compares an old and a new version of a Terms of Service or Privacy Policy, matches clauses by meaning (even when rewritten), and uses an LLM to tag each change High, Medium or Low risk with a one-sentence plain-English summary.

## How it works

The pipeline is five small steps in `analyzer/`, and every step passes the same data shape: a list of `Clause` objects (`id` like `"old-12"`, `text`, optional `section` heading, `position`). See `analyzer/clause.py`.

1. `loader.py` reads `data/<company>/old.txt` and `new.txt`.
2. `segment.py` splits on blank lines, so each paragraph is one clause. Short one-line paragraphs with no ending punctuation are treated as section headings.
3. `match.py` embeds every clause with SentenceTransformers (`all-MiniLM-L6-v2`) and pairs old and new clauses one-to-one by cosine similarity, best match first. Below 0.6 an old clause counts as removed and a leftover new clause as added. Above 0.95 the pair counts as unchanged and is hidden.
4. `llm.py` sends each changed, added or removed clause to Claude, which returns `{risk, summary}` as JSON. The risk definitions are written in the prompt there. Answers are cached in `cache/llm_cache.json` so you don't pay twice.
5. `app.py` is the Streamlit page: pick a company, see a table sorted by risk, and expand any row for old and new text side by side.

`pipeline.py` glues the steps together. To add HTML parsing later, add a loader that produces the same text or clause list. To add BM25, blend a second score matrix into `sim` in `match.py`. A classifier can sit next to the LLM step.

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

Set your Anthropic API key (get one at https://platform.claude.com). For the current terminal only:

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

To keep it for every new terminal: `setx ANTHROPIC_API_KEY "sk-ant-..."`, then open a new terminal. Without a key the app still runs and shows the matching, just without risk tags. The model defaults to `claude-opus-5-5`; set `TOS_MODEL` to use another.

## Run

```powershell
streamlit run app.py
```

It opens in your browser. Run the tests with `pytest`.

## Adding real policies

`data/sample_co/` is a made-up example so the app works out of the box. For each real company, create a folder such as `data/spotify/` with `old.txt` and `new.txt`. Get old versions from the [Wayback Machine](https://web.archive.org/) by opening the policy URL and choosing an older snapshot, then copy the text into the file. Keep a blank line between paragraphs, and put each section heading on its own line. Delete `data/sample_co/` (or leave it) once you have real data.

## Evaluation

```powershell
python evaluate.py export
```

This writes `eval/to_label.csv` with up to 50 rows spread across companies. Fill in `match_correct` (Y/N: is the pairing right?) and `risk_correct` (Y/N: do you agree with the risk tag?), save it as `eval/labels.csv`, then run:

```powershell
python evaluate.py score
```

It prints alignment accuracy and risk tag accuracy as percentages.
