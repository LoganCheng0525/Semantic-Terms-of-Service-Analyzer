"""Ask an LLM to tag each change with a risk level and a one-sentence summary.

Everything provider-specific lives in `_call_claude`. To use a different
provider, write another function with the same input/output and point
`classify_change` at it.

Needs ANTHROPIC_API_KEY set in your environment (see README).
"""
import os
from typing import Literal

from pydantic import BaseModel

from .clause import Change

MODEL = os.environ.get("TOS_MODEL", "claude-opus-5-5")

SYSTEM_PROMPT = """You review changes between an old and a new version of a website's Terms of Service or Privacy Policy, for ordinary users.

You get one change: a clause that was changed, added, or removed. Decide how much it matters to the user's rights and give a risk level:

High: the change takes away user rights or adds real exposure. Examples: new mandatory arbitration or class-action waivers, selling or sharing personal data with third parties, new rights to use user content (including for AI training), broader data collection (location, biometrics, contacts), longer data retention, removing the right to delete data, shifting liability or indemnity onto the user, changing terms without notice.
Medium: a meaningful change users should know about but which does not clearly remove a right. Examples: new data uses within the same company, changed notice periods, new fees or auto-renewal wording, changed account termination rules, changed governing law or venue.
Low: wording, formatting, clarification, contact details, or changes that favor the user.

Reply with the risk level and exactly one plain-English sentence (under 30 words) saying what changed and why it matters. Do not quote the clause back."""


class RiskResult(BaseModel):
    risk: Literal["High", "Medium", "Low"]
    summary: str


def _build_prompt(change: Change) -> str:
    old = change.old.text if change.old else "(none: this clause is new)"
    new = change.new.text if change.new else "(none: this clause was removed)"
    section = (change.new or change.old).section or "unknown"
    return f"Change type: {change.kind}\nSection: {section}\n\nOLD CLAUSE:\n{old}\n\nNEW CLAUSE:\n{new}"


_client = None


def _call_claude(prompt: str) -> RiskResult:
    global _client
    import anthropic  # imported here so the rest of the app works without the package/key
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    response = _client.beta.messages.parse(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_format=RiskResult,
        output_config={"effort": "low"},  # a short classification does not need deep thinking
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if the model declines, the API retries on a fallback model
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        return RiskResult(risk="Medium", summary="The model did not return a result; review this clause by hand.")
    return response.parsed_output


def classify_change(change: Change) -> RiskResult:
    return _call_claude(_build_prompt(change))


def has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))
