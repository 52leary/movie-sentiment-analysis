from pathlib import Path

from snownlp import SnowNLP, sentiment

from app.workers.nlp.analyzers.base import SentimentAnalysisResult
from app.workers.nlp.bias_rules import apply_bias_correction
from app.workers.nlp.keywords import KeywordExtractor
from app.workers.nlp.paths import resolve_runtime_path


class SnowNLPSentimentAnalyzer:
    def __init__(
        self,
        model_path: str,
        dictionary_path: str | None,
        top_k: int,
        positive_threshold: float,
        neutral_threshold: float,
    ) -> None:
        self.model_path = model_path
        self.positive_threshold = positive_threshold
        self.neutral_threshold = neutral_threshold
        self.keyword_extractor = KeywordExtractor(dictionary_path=dictionary_path, top_k=top_k)
        self.model_source = self._load_model()

    def _load_model(self) -> str:
        model_candidate = resolve_runtime_path(self.model_path)
        python3_candidate = model_candidate.with_name(f"{model_candidate.name}.3")
        if model_candidate.exists() or python3_candidate.exists():
            sentiment.load(str(model_candidate))
            return "domain"
        return "builtin"

    def analyze(self, text: str) -> SentimentAnalysisResult:
        normalized = text.strip()
        raw_score = float(SnowNLP(normalized).sentiments) if normalized else 0.5
        corrected = apply_bias_correction(normalized, raw_score)
        keywords = self.keyword_extractor.extract(normalized)
        return SentimentAnalysisResult(
            score=corrected.adjusted_score,
            polarity=self._map_polarity(corrected.adjusted_score),
            keywords=keywords,
            corrections=corrected.matched_terms,
            raw_score=raw_score,
        )

    def _map_polarity(self, score: float) -> str:
        if score >= self.positive_threshold:
            return "POSITIVE"
        if score >= self.neutral_threshold:
            return "NEUTRAL"
        return "NEGATIVE"
