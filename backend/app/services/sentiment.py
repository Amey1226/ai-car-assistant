"""Lightweight sentiment detection used to adapt response tone.

A lexicon scorer is the primary signal (instant, deterministic); it covers
the cases that matter in a cabin context (frustration with the assistant,
urgency, satisfaction). Falls back to 'neutral'.
"""
import re

LABELS = ["happy", "angry", "frustrated", "neutral"]

_LEXICON = {
    "angry": [r"\bangry\b", r"\bfurious\b", r"\bhate\b", r"\bterrible\b", r"\bworst\b",
              r"\bstupid\b", r"\buseless\b", r"damn", r"!!+"],
    "frustrated": [r"\bagain\b.*\bnot\b", r"\bstill (not|doesn'?t)\b", r"\bwhy (won'?t|isn'?t|can'?t)\b",
                   r"\bnot working\b", r"\bannoying\b", r"\bfrustrat\w+", r"\bcome on\b", r"\bugh+\b",
                   r"\bI (already|just) (said|told)\b"],
    "happy": [r"\bthanks?\b", r"\bthank you\b", r"\bgreat\b", r"\bawesome\b", r"\bperfect\b",
              r"\blove (it|this)\b", r"\bnice\b", r":\)", r"\bgood job\b"],
}

TONE_GUIDANCE = {
    "happy": "The driver is in a good mood. Be warm and upbeat.",
    "angry": "The driver is angry. Be calm, brief, and apologetic; act immediately, do not over-explain.",
    "frustrated": "The driver is frustrated. Acknowledge the issue, be concise, confirm the action clearly.",
    "neutral": "Be helpful, concise, and friendly.",
}


def detect_sentiment(text: str) -> str:
    lowered = text.lower()
    scores = {label: 0 for label in _LEXICON}
    for label, patterns in _LEXICON.items():
        for pattern in patterns:
            if re.search(pattern, lowered):
                scores[label] += 1
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "neutral"
