"""Ask an LLM to tag each change with a risk level and a one-sentence summary.

Uses LiteLLM, so any provider works. Pick one with the LLM_MODEL environment
variable in LiteLLM's "provider/model" form, and set that provider's own key:

    gemini/gemini-3.8-flash      GEMINI_API_KEY      (default, has a free tier)
    openai/gpt-5                 OPENAI_API_KEY
    ollama/llama3                (runs locally, no key)

Full provider list: https://docs.litellm.ai/docs/providers

Changes are sent in batches of BATCH_SIZE per request (set it with the
LLM_BATCH_SIZE environment variable), so a whole policy needs only a few
requests. This matters on free tiers that allow only a few dozen requests a day.
"""
import json
import os
import re
import time
from typing import Literal

from pydantic import BaseModel, ValidationError

from .clause import Change

DEFAULT_MODEL = "gemini/gemini-3.8-flash"
MODEL = os.environ.get("LLM_MODEL", DEFAULT_MODEL)
BATCH_SIZE = int(os.environ.get("LLM_BATCH_SIZE", "40"))
MINUTE_LIMIT_WAIT = 30  # seconds to wait after a per-minute rate limit
MINUTE_LIMIT_TRIES = 3  # attempts per batch before giving up on rate limits

SYSTEM_PROMPT = """You review changes between an old and a new version of a website's Terms of Service or Privacy Policy, for ordinary users.

You get a numbered list of changes. Each one is a clause that was changed, added, or removed. For each change, decide how much it matters to the user's rights and give a risk level:

High: the change takes away user rights or adds real exposure. Examples: new mandatory arbitration or class-action waivers, selling or sharing personal data with third parties, new rights to use user content (including for AI training), broader data collection (location, biometrics, contacts), longer data retention, removing the right to delete data, shifting liability or indemnity onto the user, changing terms without notice.
Medium: a meaningful change users should know about but which does not clearly remove a right. Examples: new data uses within the same company, changed notice periods, new fees or auto-renewal wording, changed account termination rules, changed governing law or venue.
Low: wording, formatting, clarification, contact details, or changes that favor the user.

Judge each change on its own. Reply with ONLY a JSON array, no other text, with exactly one object per change, in this form:
[{"id": <the change's number>, "risk": "High" | "Medium" | "Low", "summary": "<one plain-English sentence, under 30 words, saying what changed and why it matters>"}, ...]
Do not quote the clauses back."""


class RiskResult(BaseModel):
    """One validated answer from the model."""

    risk: Literal["High", "Medium", "Low"]
    summary: str


class QuotaExhausted(Exception):
    """The provider's daily quota is used up, so further calls in this run would fail too."""


def _format_change(number: int, change: Change) -> str:
    """One numbered change as it appears in the prompt."""
    old = change.old.text if change.old else "(none: this clause is new)"
    new = change.new.text if change.new else "(none: this clause was removed)"
    section = (change.new or change.old).section or "unknown"
    return f"### Change {number}\nType: {change.kind}\nSection: {section}\nOLD CLAUSE:\n{old}\nNEW CLAUSE:\n{new}"


def build_batch_prompt(changes: list[Change]) -> str:
    """The user message for one batch: every change, numbered from 1."""
    return "\n\n".join(_format_change(i, c) for i, c in enumerate(changes, start=1))


def parse_batch_response(text: str | None, count: int) -> dict[int, RiskResult]:
    """Read the model's reply into {change number: RiskResult}, numbers starting at 1.

    Tolerates ```json fences, extra words around the list, and ids given as
    strings. Items that are missing or invalid are simply left out.
    """
    if not text:
        return {}
    found = re.search(r"\[.*\]", text, re.DOTALL)
    if not found:
        return {}
    try:
        items = json.loads(found.group(0))
    except json.JSONDecodeError:
        return {}
    results = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            number = int(str(item.get("id")).strip().lstrip("#"))
            risk = item.get("risk")
            risk = risk.strip().capitalize() if isinstance(risk, str) else risk
            result = RiskResult.model_validate({"risk": risk, "summary": item.get("summary")})
        except (ValueError, ValidationError):
            continue
        if 1 <= number <= count:
            results[number] = result
    return results


def _is_daily_quota(err: Exception) -> bool:
    """True when a rate-limit error means the daily quota is gone (waiting a minute won't help)."""
    text = str(err).lower()
    return any(s in text for s in ("per day", "perday", "daily", "insufficient_quota", "billing"))


def _short_error(err: Exception) -> str:
    """First line of an error, without the long JSON body some providers attach."""
    text = str(err).strip()
    return text.splitlines()[0][:200] if text else type(err).__name__


def classify_batch(changes: list[Change]) -> dict[int, RiskResult]:
    """Tag a list of changes with a single request.

    Returns {index in `changes`: RiskResult}. Changes the model skipped or
    answered badly are missing from the result. Raises QuotaExhausted when the
    provider's daily quota is used up.
    """
    import litellm  # imported here so the rest of the app works without the package/key

    litellm.suppress_debug_info = True
    for attempt in range(MINUTE_LIMIT_TRIES):
        try:
            response = litellm.completion(
                model=MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_batch_prompt(changes)},
                ],
                num_retries=0,  # retries are handled here, so a used-up daily quota is not hit again and again
            )
            break
        except litellm.RateLimitError as err:
            if _is_daily_quota(err) or attempt == MINUTE_LIMIT_TRIES - 1:
                raise QuotaExhausted(_short_error(err)) from err
            print(f"Rate limited by {MODEL}; waiting {MINUTE_LIMIT_WAIT}s before trying again.")
            time.sleep(MINUTE_LIMIT_WAIT)
        except Exception as err:  # noqa: BLE001  one bad call should not crash the whole run
            print(f"LLM call failed ({MODEL}): {_short_error(err)}")
            return {}
    parsed = parse_batch_response(response.choices[0].message.content, len(changes))
    return {number - 1: result for number, result in parsed.items()}


def missing_keys(model: str | None = None) -> list[str]:
    """Names of the key environment variables the chosen provider needs but are not set."""
    try:
        import litellm
    except ImportError:
        return ["(litellm is not installed: run pip install -r requirements.txt)"]
    return litellm.validate_environment(model or MODEL).get("missing_keys", [])


def has_api_key(model: str | None = None) -> bool:
    """True when every key the chosen provider needs is set."""
    return not missing_keys(model)
