from dataclasses import dataclass


NEGATION_RULES: tuple[tuple[str, str], ...] = (
    ("不喜欢", "negation:not_like"),
    ("不好看", "negation:not_good"),
    ("没感觉", "negation:no_feel"),
    ("不推荐", "negation:not_recommend"),
    ("不太行", "negation:not_good_enough"),
    ("有问题", "negation:problem"),
    ("看不下去", "negation:cannot_continue"),
    ("烂片", "negation:bad_movie"),
    ("浪费时间", "negation:waste_time"),
)
CONTRAST_TERMS: tuple[str, ...] = ("但是", "不过", "可惜", "却")
NEGATIVE_CONTEXT_TERMS: tuple[str, ...] = ("崩了", "太差", "烂", "劝退", "浪费时间", "难受")
MOVIE_CONTEXT_TERMS: tuple[str, ...] = ("恐怖", "血腥", "压抑", "阴间", "疯感", "上头")
PRAISE_TERMS: tuple[str, ...] = ("到位", "拉满", "带劲", "绝了", "有感觉", "在线")
REJECT_TERMS: tuple[str, ...] = ("过头", "劝退", "不适", "难受", "生理不适")
POLARITY_LABELS: tuple[str, ...] = ("POSITIVE", "NEUTRAL", "NEGATIVE")


@dataclass(slots=True)
class CalibrationResult:
    final_label: str
    final_score: float
    confidence: float
    rule_hits: list[str]
    adjusted_probs: dict[str, float]


def _normalize_probs(probs: dict[str, float]) -> dict[str, float]:
    cleaned = {label: max(0.0, float(probs.get(label, 0.0))) for label in POLARITY_LABELS}
    total = sum(cleaned.values())
    if total <= 0:
        return {"POSITIVE": 0.0, "NEUTRAL": 1.0, "NEGATIVE": 0.0}
    return {label: value / total for label, value in cleaned.items()}


def _apply_delta(adjusted: dict[str, float], label: str, delta: float) -> None:
    adjusted[label] = max(0.0, adjusted.get(label, 0.0) + delta)


def calibrate_sentiment(
    text: str,
    rating_stars: int | None,
    raw_label: str,
    raw_probs: dict[str, float],
    low_confidence_threshold: float,
) -> CalibrationResult:
    adjusted = _normalize_probs(raw_probs)
    rule_hits: list[str] = []

    for phrase, rule_hit in NEGATION_RULES:
        if phrase in text:
            _apply_delta(adjusted, "NEGATIVE", 0.22)
            _apply_delta(adjusted, "NEUTRAL", -0.08)
            _apply_delta(adjusted, "POSITIVE", -0.06)
            rule_hits.append(rule_hit)

    for term in CONTRAST_TERMS:
        if term in text:
            tail = text.split(term, 1)[1]
            if any(token in tail for token in NEGATIVE_CONTEXT_TERMS):
                _apply_delta(adjusted, "NEGATIVE", 0.18)
                _apply_delta(adjusted, "POSITIVE", -0.05)
                rule_hits.append("contrast:after_turn_negative")
            break

    has_movie_context = any(term in text for term in MOVIE_CONTEXT_TERMS)
    if has_movie_context and any(term in text for term in PRAISE_TERMS):
        _apply_delta(adjusted, "POSITIVE", 0.2)
        _apply_delta(adjusted, "NEGATIVE", -0.04)
        rule_hits.append("movie_context:praise_combo")
    if has_movie_context and any(term in text for term in REJECT_TERMS):
        _apply_delta(adjusted, "NEGATIVE", 0.2)
        _apply_delta(adjusted, "POSITIVE", -0.04)
        rule_hits.append("movie_context:reject_combo")

    if rating_stars in {1, 2}:
        _apply_delta(adjusted, "NEGATIVE", 0.08)
        rule_hits.append("rating:low")
    elif rating_stars in {4, 5}:
        _apply_delta(adjusted, "POSITIVE", 0.08)
        rule_hits.append("rating:high")

    if max(raw_probs.values() or [0.0]) < low_confidence_threshold and raw_label.upper() == "NEUTRAL":
        _apply_delta(adjusted, "NEUTRAL", -0.05)
        rule_hits.append("confidence:low")

    adjusted = _normalize_probs(adjusted)
    final_label = max(adjusted.items(), key=lambda item: item[1])[0]
    confidence = round(adjusted[final_label], 4)
    final_score = round(adjusted["POSITIVE"], 4)
    return CalibrationResult(
        final_label=final_label,
        final_score=final_score,
        confidence=confidence,
        rule_hits=rule_hits,
        adjusted_probs={label: round(score, 4) for label, score in adjusted.items()},
    )
