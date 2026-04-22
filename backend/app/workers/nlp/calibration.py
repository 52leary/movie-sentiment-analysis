from dataclasses import dataclass

SCORE_STRETCH_EXPONENT = 0.8
RULE_DELTA_CAP = 0.32
LOW_CONFIDENCE_BALANCE_DELTA = 0.04
RAW_LABEL_PRESERVE_DELTA = 0.02
RAW_LABEL_PRESERVE_MAX_GAP = 0.08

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
NEGATIVE_CONTEXT_TERMS: tuple[str, ...] = (
    "崩了",
    "太差",
    "烂",
    "作呕",
    "劝退",
    "浪费时间",
    "难受",
    "拖沓",
    "无聊",
    "没劲",
    "薄弱",
    "混乱",
    "乱",
    "尴尬",
    "败笔",
)
MOVIE_CONTEXT_TERMS: tuple[str, ...] = ("恐怖", "血腥", "压抑", "阴间", "疯感", "上头")
PRAISE_TERMS: tuple[str, ...] = ("到位", "拉满", "带劲", "绝了", "有感觉", "在线")
REJECT_TERMS: tuple[str, ...] = ("过头", "劝退", "不适", "难受", "生理不适")
MILD_NEUTRAL_TERMS: tuple[str, ...] = (
    "还行",
    "一般",
    "能看",
    "中规中矩",
    "就那样",
    "尚可",
    "还可以",
    "普普通通",
)
STRONG_POSITIVE_TERMS: tuple[str, ...] = (
    "绝了",
    "封神",
    "神作",
    "惊艳",
    "惊喜",
    "震撼",
    "完美之作",
    "强烈推荐",
    "值回票价",
    "年度最佳",
)
STRONG_NEGATIVE_TERMS: tuple[str, ...] = (
    "烂片",
    "难看",
    "看不下去",
    "浪费时间",
    "崩了",
    "作呕",
    "劝退",
    "太差",
    "年度最烂",
    "毫无优点",
    "尴尬",
    "没劲",
)
POLARITY_LABELS: tuple[str, ...] = ("POSITIVE", "NEGATIVE")


@dataclass(slots=True)
class CalibrationResult:
    final_label: str
    final_score: float
    confidence: float
    rule_hits: list[str]
    adjusted_probs: dict[str, float]


def _normalize_probs(probs: dict[str, float]) -> dict[str, float]:
    positive = max(0.0, float(probs.get("POSITIVE", 0.0)))
    negative = max(0.0, float(probs.get("NEGATIVE", 0.0)))
    neutral = max(0.0, float(probs.get("NEUTRAL", 0.0)))

    # If an upstream model still exposes NEUTRAL, collapse it into binary mass.
    positive += neutral * 0.5
    negative += neutral * 0.5

    total = positive + negative
    if total <= 0:
        return {"POSITIVE": 0.5, "NEGATIVE": 0.5}
    return {"POSITIVE": positive / total, "NEGATIVE": negative / total}


def _apply_delta(adjusted: dict[str, float], label: str, delta: float) -> None:
    adjusted[label] = max(0.0, adjusted.get(label, 0.0) + delta)


def _apply_signed_delta(adjusted: dict[str, float], delta: float) -> None:
    if delta == 0:
        return
    bounded_delta = min(max(delta, -RULE_DELTA_CAP), RULE_DELTA_CAP)
    if bounded_delta > 0:
        _apply_delta(adjusted, "POSITIVE", bounded_delta)
        _apply_delta(adjusted, "NEGATIVE", -(bounded_delta * 0.75))
        return
    _apply_delta(adjusted, "NEGATIVE", abs(bounded_delta))
    _apply_delta(adjusted, "POSITIVE", bounded_delta * 0.75)


def _stretch_binary_score(adjusted: dict[str, float]) -> float:
    signed_gap = min(
        max(float(adjusted.get("POSITIVE", 0.5)) - float(adjusted.get("NEGATIVE", 0.5)), -1.0),
        1.0,
    )
    if signed_gap == 0:
        return 0.5

    stretched_gap = abs(signed_gap) ** SCORE_STRETCH_EXPONENT
    return round(0.5 + 0.5 * (1 if signed_gap > 0 else -1) * stretched_gap, 4)


def calibrate_sentiment(
    text: str,
    rating_stars: int | None,
    raw_label: str,
    raw_probs: dict[str, float],
    low_confidence_threshold: float,
) -> CalibrationResult:
    adjusted = _normalize_probs(raw_probs)
    rule_hits: list[str] = []
    prob_gap = abs(adjusted["POSITIVE"] - adjusted["NEGATIVE"])
    confidence = max(adjusted.values() or [0.0])
    low_confidence = confidence < low_confidence_threshold
    normalized_label = raw_label.upper()
    has_strong_positive = any(term in text for term in STRONG_POSITIVE_TERMS)
    has_strong_negative = any(term in text for term in STRONG_NEGATIVE_TERMS)
    has_mild_neutral = any(term in text for term in MILD_NEUTRAL_TERMS)
    has_movie_context = any(term in text for term in MOVIE_CONTEXT_TERMS)
    has_positive_context_combo = has_movie_context and any(term in text for term in PRAISE_TERMS)
    has_negative_context_combo = has_movie_context and any(term in text for term in REJECT_TERMS)

    for phrase, rule_hit in NEGATION_RULES:
        if phrase in text:
            _apply_signed_delta(adjusted, -0.12)
            rule_hits.append(rule_hit)

    for term in CONTRAST_TERMS:
        if term in text:
            tail = text.split(term, 1)[1]
            if any(token in tail for token in NEGATIVE_CONTEXT_TERMS):
                _apply_signed_delta(adjusted, -0.12)
                rule_hits.append("contrast:after_turn_negative")
            elif any(token in tail for token in STRONG_POSITIVE_TERMS + PRAISE_TERMS):
                _apply_signed_delta(adjusted, 0.08)
                rule_hits.append("contrast:after_turn_positive")
            break

    if has_positive_context_combo:
        _apply_signed_delta(adjusted, 0.1)
        rule_hits.append("movie_context:praise_combo")
    if has_negative_context_combo:
        _apply_signed_delta(adjusted, -0.1)
        rule_hits.append("movie_context:reject_combo")

    if has_strong_positive:
        _apply_signed_delta(adjusted, 0.14)
        rule_hits.append("lexicon:strong_positive")
    if has_strong_negative:
        _apply_signed_delta(adjusted, -0.16)
        rule_hits.append("lexicon:strong_negative")

    if rating_stars == 1:
        _apply_signed_delta(adjusted, -0.16)
        rule_hits.append("rating:very_low")
    elif rating_stars == 2:
        _apply_signed_delta(adjusted, -0.1)
        rule_hits.append("rating:low")
    elif rating_stars == 3:
        if adjusted["POSITIVE"] > adjusted["NEGATIVE"]:
            _apply_signed_delta(adjusted, -0.04)
        elif adjusted["NEGATIVE"] > adjusted["POSITIVE"]:
            _apply_signed_delta(adjusted, 0.04)
        rule_hits.append("rating:mid")
    elif rating_stars == 4:
        _apply_signed_delta(adjusted, 0.1)
        rule_hits.append("rating:high")
    elif rating_stars == 5:
        _apply_signed_delta(adjusted, 0.16)
        rule_hits.append("rating:very_high")

    if (
        low_confidence
        and not has_strong_positive
        and not has_strong_negative
        and not has_positive_context_combo
        and not has_negative_context_combo
        and (prob_gap <= 0.1 or has_mild_neutral or rating_stars == 3)
    ):
        leading_positive = adjusted["POSITIVE"] >= adjusted["NEGATIVE"]
        _apply_signed_delta(
            adjusted,
            -LOW_CONFIDENCE_BALANCE_DELTA if leading_positive else LOW_CONFIDENCE_BALANCE_DELTA,
        )
        rule_hits.append("confidence:keep_balanced")

    if normalized_label in POLARITY_LABELS and not low_confidence and prob_gap <= RAW_LABEL_PRESERVE_MAX_GAP:
        _apply_signed_delta(
            adjusted,
            RAW_LABEL_PRESERVE_DELTA if normalized_label == "POSITIVE" else -RAW_LABEL_PRESERVE_DELTA,
        )
        rule_hits.append("confidence:preserve_raw_label")

    adjusted = _normalize_probs(adjusted)
    final_label = "POSITIVE" if adjusted["POSITIVE"] >= adjusted["NEGATIVE"] else "NEGATIVE"
    confidence = round(adjusted[final_label], 4)
    final_score = _stretch_binary_score(adjusted)
    return CalibrationResult(
        final_label=final_label,
        final_score=final_score,
        confidence=confidence,
        rule_hits=rule_hits,
        adjusted_probs={label: round(score, 4) for label, score in adjusted.items()},
    )
