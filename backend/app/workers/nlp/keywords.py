from pathlib import Path

import jieba
import jieba.analyse


class KeywordExtractor:
    def __init__(self, dictionary_path: str | None, top_k: int = 8) -> None:
        self.top_k = top_k
        if dictionary_path and Path(dictionary_path).exists():
            jieba.load_userdict(dictionary_path)

    def extract(self, text: str) -> list[str]:
        normalized = text.strip()
        if not normalized:
            return []

        keywords = jieba.analyse.extract_tags(normalized, topK=self.top_k, withWeight=False)
        return [keyword.strip() for keyword in keywords if keyword.strip()]
