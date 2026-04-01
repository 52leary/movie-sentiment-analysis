from dataclasses import dataclass
from typing import Protocol


@dataclass(slots=True)
class SentimentAnalysisResult:
    score: float
    polarity: str
    keywords: list[str]
    corrections: list[str]
    raw_score: float | None = None


class BaseSentimentAnalyzer(Protocol):
    def analyze(self, text: str) -> SentimentAnalysisResult:
        ...
