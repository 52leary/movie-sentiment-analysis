import re


_WHITESPACE_PATTERN = re.compile(r"\s+")
_REPEATED_PUNCT_PATTERN = re.compile(r"[!！?？~～]{2,}")


def normalize_review_text(text: str) -> str:
    normalized = _WHITESPACE_PATTERN.sub(" ", text.strip())
    return _REPEATED_PUNCT_PATTERN.sub("！", normalized)
