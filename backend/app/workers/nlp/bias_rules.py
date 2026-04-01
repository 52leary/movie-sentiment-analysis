from dataclasses import dataclass


POSITIVE_CONTEXT_TERMS = {
    "恐怖",
    "血腥",
    "压抑",
    "阴间",
    "窒息感",
    "疯感",
    "上头",
}


@dataclass(slots=True)
class BiasCorrectionResult:
    adjusted_score: float
    matched_terms: list[str]


def apply_bias_correction(text: str, raw_score: float) -> BiasCorrectionResult:
    matched_terms = [term for term in POSITIVE_CONTEXT_TERMS if term in text]
    if not matched_terms:
        return BiasCorrectionResult(adjusted_score=raw_score, matched_terms=[])

    adjusted_score = min(raw_score + 0.22, 0.92)
    return BiasCorrectionResult(adjusted_score=adjusted_score, matched_terms=matched_terms)
