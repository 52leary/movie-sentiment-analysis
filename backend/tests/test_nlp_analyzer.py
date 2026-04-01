from app.workers.nlp.analyzers.snownlp_analyzer import SnowNLPSentimentAnalyzer
from app.workers.nlp.keywords import KeywordExtractor


def test_keyword_extractor_keeps_movie_terms(tmp_path):
    dictionary = tmp_path / "movie_dict.txt"
    dictionary.write_text("运镜 10 nz\n配乐 10 nz\n", encoding="utf-8")
    extractor = KeywordExtractor(dictionary_path=str(dictionary), top_k=5)

    keywords = extractor.extract("这部片的运镜和配乐都很上头")

    assert "运镜" in keywords
    assert "配乐" in keywords


def test_analyzer_falls_back_when_domain_model_is_missing(monkeypatch, tmp_path):
    class FakeSnow:
        def __init__(self, text):
            self.sentiments = 0.2

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.snownlp_analyzer.SnowNLP",
        FakeSnow,
    )

    analyzer = SnowNLPSentimentAnalyzer(
        model_path=str(tmp_path / "missing.marshal"),
        dictionary_path=None,
        top_k=5,
        positive_threshold=0.65,
        neutral_threshold=0.4,
    )

    result = analyzer.analyze("剧情一般，但不算很差")

    assert analyzer.model_source == "builtin"
    assert result.score == 0.2
    assert result.polarity == "NEGATIVE"


def test_analyzer_corrects_horror_praise_terms(monkeypatch, tmp_path):
    class FakeSnow:
        def __init__(self, text):
            self.sentiments = 0.18

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.snownlp_analyzer.SnowNLP",
        FakeSnow,
    )

    analyzer = SnowNLPSentimentAnalyzer(
        model_path=str(tmp_path / "missing.marshal"),
        dictionary_path=None,
        top_k=5,
        positive_threshold=0.65,
        neutral_threshold=0.4,
    )

    result = analyzer.analyze("恐怖又血腥，氛围太到位了")

    assert "恐怖" in result.corrections
    assert result.score > 0.18
    assert result.polarity in {"NEUTRAL", "POSITIVE"}
