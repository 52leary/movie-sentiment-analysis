from dataclasses import dataclass
from typing import Protocol


@dataclass(slots=True)
class SentimentAnalysisResult:
    score: float
    polarity: str
    keywords: list[str]
    corrections: list[str]
    raw_score: float | None = None


@dataclass(slots=True)
class RawSentimentResult:
    raw_polarity: str
    raw_confidence: float
    raw_probs: dict[str, float]


class BaseSentimentAnalyzer(Protocol):
    def analyze(self, text: str) -> SentimentAnalysisResult:
        ...


class RawSentimentAnalyzer(Protocol):
    def analyze(self, text: str) -> RawSentimentResult:
        ...
