"""Hand-check evaluation.

Step 1, export rows to label (up to 50, spread across companies):
    python evaluate.py export
  This writes eval/to_label.csv. Open it in Excel or VS Code and fill in:
    match_correct  Y or N  (is the old/new pairing right? for added/removed: is it really added/removed?)
    risk_correct   Y or N  (do you agree with the risk tag?)
  Save it as eval/labels.csv.

Step 2, score it:
    python evaluate.py score
"""
import csv
import sys
from pathlib import Path

from analyzer.loader import list_companies
from analyzer.pipeline import analyze

EVAL_DIR = Path(__file__).resolve().parent / "eval"
FIELDS = ["company", "kind", "similarity", "old_id", "new_id", "old_text", "new_text",
          "risk", "summary", "match_correct", "risk_correct"]


def export(limit: int = 50) -> None:
    """Write the top-ranked results of each company to eval/to_label.csv."""
    companies = list_companies()
    per_company = max(1, limit // max(1, len(companies)))
    rows = []
    for company in companies:
        for c in analyze(company)[0][:per_company]:
            rows.append({
                "company": company, "kind": c.kind, "similarity": round(c.similarity, 3),
                "old_id": c.old.id if c.old else "", "new_id": c.new.id if c.new else "",
                "old_text": c.old.text if c.old else "", "new_text": c.new.text if c.new else "",
                "risk": c.risk or "", "summary": c.summary or "",
                "match_correct": "", "risk_correct": "",
            })
    EVAL_DIR.mkdir(exist_ok=True)
    out = EVAL_DIR / "to_label.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows[:limit])
    print(f"Wrote {min(len(rows), limit)} rows to {out}. Fill it in and save as eval/labels.csv")


def _pct(rows: list[dict], column: str) -> str:
    """Share of filled-in cells in `column` that start with Y, e.g. "39/48 = 81.2%"."""
    answered = [r[column].strip().upper() for r in rows if r[column].strip()]
    if not answered:
        return "no labels"
    yes = sum(a.startswith("Y") for a in answered)
    return f"{yes}/{len(answered)} = {100 * yes / len(answered):.1f}%"


def score(path: Path = EVAL_DIR / "labels.csv") -> None:
    """Print alignment and risk tag accuracy for a labeled file."""
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    print(f"Alignment accuracy: {_pct(rows, 'match_correct')}")
    print(f"Risk tag accuracy:  {_pct(rows, 'risk_correct')}")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "export":
        export()
    elif command == "score":
        score(Path(sys.argv[2]) if len(sys.argv) > 2 else EVAL_DIR / "labels.csv")
    else:
        print(__doc__)
