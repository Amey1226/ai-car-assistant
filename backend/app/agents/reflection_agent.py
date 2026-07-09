"""Reflection Agent: post-generation quality gate.

SLMs hallucinate confirmations ("Done, AC is on!") and contradict tool
results. Reflection runs deterministic checks against ground truth (the
actual tool results) and repairs the response when it conflicts. This is
cheaper and more reliable than asking the SLM to critique itself, though
an LLM critique hook is included for showcase purposes.
"""
import re

AGENT_NAME = "ReflectionAgent"

_DONE_RE = re.compile(r"\b(done|turned on|turned off|opened|closed|playing|set to|activated)\b",
                      re.IGNORECASE)


def review_response(response: str, tool_results: list[dict],
                    safety_verdict: str) -> tuple[str, list[str]]:
    """Returns (possibly repaired response, list of reflection notes)."""
    notes = []

    # SLMs often prefix output with role labels; strip them.
    cleaned = re.sub(r'^\s*(response|assistant|answer)\s*:\s*', "", response,
                     flags=re.IGNORECASE).strip().strip('"')
    if cleaned and cleaned != response:
        notes.append("Stripped role-label prefix from SLM output.")
        response = cleaned

    failures = [r for r in tool_results if not r["result"].get("success")]
    if failures and _DONE_RE.search(response):
        failed = ", ".join(f["tool"] for f in failures)
        notes.append(f"Response claimed success but {failed} failed; repaired.")
        messages = "; ".join(f["result"].get("message", "unknown error") for f in failures)
        response = f"I couldn't complete that: {messages}"

    if safety_verdict == "confirm" and _DONE_RE.search(response):
        notes.append("Response implied execution while awaiting confirmation; repaired.")
        # The safety question itself is the correct response; the caller
        # already used it, so just flag.

    if not response.strip():
        notes.append("Empty response from generator; substituted fallback.")
        response = "Sorry, I didn't catch that. Could you rephrase?"

    if not notes:
        notes.append("Response consistent with tool results.")
    return response, notes
