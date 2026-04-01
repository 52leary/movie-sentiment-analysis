from app.workers.nlp.analyzers.base import RawSentimentResult


def _resolve_device_id(device: str) -> int:
    normalized = device.strip().lower()
    if normalized == "cpu":
        return -1
    if normalized.startswith("cuda:"):
        try:
            return int(normalized.split(":", 1)[1])
        except ValueError:
            return 0
    if normalized == "cuda":
        return 0
    return -1


def build_text_classification_pipeline(model_name: str, device: str):
    from transformers import pipeline

    return pipeline(
        "text-classification",
        model=model_name,
        tokenizer=model_name,
        top_k=None,
        device=_resolve_device_id(device),
    )


def _to_polarity_label(label: str) -> str:
    value = label.upper()
    if "POS" in value:
        return "POSITIVE"
    if "NEU" in value:
        return "NEUTRAL"
    if "NEG" in value:
        return "NEGATIVE"
    if value in {"LABEL_0", "0"}:
        return "NEGATIVE"
    if value in {"LABEL_1", "1"}:
        return "POSITIVE"
    return "NEUTRAL"


class TransformerSentimentAnalyzer:
    def __init__(self, model_name: str, device: str = "cpu", batch_size: int = 16) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.pipeline = build_text_classification_pipeline(model_name=model_name, device=device)

    def analyze(self, text: str) -> RawSentimentResult:
        outputs = self.pipeline([text], batch_size=self.batch_size)
        candidates = outputs[0] if outputs and isinstance(outputs[0], list) else outputs

        mapped = {"POSITIVE": 0.0, "NEUTRAL": 0.0, "NEGATIVE": 0.0}
        for item in candidates:
            polarity = _to_polarity_label(str(item.get("label", "")))
            mapped[polarity] = max(mapped[polarity], float(item.get("score", 0.0)))

        if mapped["NEUTRAL"] == 0.0:
            mapped["NEUTRAL"] = max(0.0, 1.0 - mapped["POSITIVE"] - mapped["NEGATIVE"])

        total = sum(mapped.values())
        if total <= 0:
            mapped = {"POSITIVE": 0.0, "NEUTRAL": 1.0, "NEGATIVE": 0.0}
        else:
            mapped = {label: score / total for label, score in mapped.items()}

        raw_polarity = max(mapped.items(), key=lambda item: item[1])[0]
        return RawSentimentResult(
            raw_polarity=raw_polarity,
            raw_confidence=round(mapped[raw_polarity], 4),
            raw_probs={label: round(score, 4) for label, score in mapped.items()},
        )
