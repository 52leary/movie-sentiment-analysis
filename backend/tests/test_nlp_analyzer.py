import time

from app.workers.nlp.analyzers.snownlp_analyzer import SnowNLPSentimentAnalyzer
from app.workers.nlp.analyzers.transformer_analyzer import TransformerSentimentAnalyzer
from app.workers.nlp.keywords import KeywordExtractor
from app.workers.nlp.train_sentiment import train_sentiment_model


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


def test_analyzer_loads_domain_model_with_python3_suffix(monkeypatch, tmp_path):
    model_path = tmp_path / "sentiment.marshal"
    python3_model = tmp_path / "sentiment.marshal.3"
    python3_model.write_text("model", encoding="utf-8")

    loaded_paths = []

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.snownlp_analyzer.sentiment.load",
        lambda path: loaded_paths.append(path),
    )

    analyzer = SnowNLPSentimentAnalyzer(
        model_path=str(model_path),
        dictionary_path=None,
        top_k=5,
        positive_threshold=0.65,
        neutral_threshold=0.4,
    )

    assert analyzer.model_source == "domain"
    assert loaded_paths == [str(model_path)]


def test_train_sentiment_model_promotes_snownlp_sharded_output(monkeypatch, tmp_path):
    positive = tmp_path / "positive.txt"
    negative = tmp_path / "negative.txt"
    positive.write_text("好看\n", encoding="utf-8")
    negative.write_text("难看\n", encoding="utf-8")
    output = tmp_path / "sentiment.marshal"

    monkeypatch.setattr("app.workers.nlp.train_sentiment.sentiment.train", lambda *args: None)

    def fake_save(path: str) -> None:
        sharded_path = tmp_path / "sentiment.marshal.tmp.3"
        sharded_path.write_text("model", encoding="utf-8")

    monkeypatch.setattr("app.workers.nlp.train_sentiment.sentiment.save", fake_save)

    model_path = train_sentiment_model(
        positive_path=positive,
        negative_path=negative,
        output_path=output,
    )

    assert model_path == output
    assert (tmp_path / "sentiment.marshal.3").exists()


def test_transformer_analyzer_maps_pipeline_output(monkeypatch):
    class FakePipeline:
        def __call__(self, texts, batch_size):
            assert texts == ["真的很好看"]
            assert batch_size == 16
            return [[
                {"label": "LABEL_2", "score": 0.76},
                {"label": "LABEL_1", "score": 0.18},
                {"label": "LABEL_0", "score": 0.06},
            ]]

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.transformer_analyzer.build_text_classification_pipeline",
        lambda *args, **kwargs: FakePipeline(),
    )

    analyzer = TransformerSentimentAnalyzer(
        model_name="fake-model",
        device="cpu",
        batch_size=16,
        label_map={"LABEL_0": "NEGATIVE", "LABEL_1": "NEUTRAL", "LABEL_2": "POSITIVE"},
    )
    result = analyzer.analyze("真的很好看")

    assert result.raw_polarity == "POSITIVE"
    assert result.raw_confidence == 0.76
    assert result.raw_probs == {"POSITIVE": 0.76, "NEUTRAL": 0.18, "NEGATIVE": 0.06}


def test_transformer_analyzer_accepts_native_neutral_output(monkeypatch):
    class FakePipeline:
        def __call__(self, texts, batch_size):
            assert texts == ["整体还行"]
            assert batch_size == 16
            return [[
                {"label": "neutral", "score": 0.61},
                {"label": "positive", "score": 0.25},
                {"label": "negative", "score": 0.14},
            ]]

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.transformer_analyzer.build_text_classification_pipeline",
        lambda *args, **kwargs: FakePipeline(),
    )

    analyzer = TransformerSentimentAnalyzer(
        model_name="fake-model",
        device="cpu",
        batch_size=16,
        label_map={"positive": "POSITIVE", "neutral": "NEUTRAL", "negative": "NEGATIVE"},
    )
    result = analyzer.analyze("整体还行")

    assert result.raw_polarity == "NEUTRAL"
    assert result.raw_confidence == 0.61
    assert result.raw_probs == {"POSITIVE": 0.25, "NEUTRAL": 0.61, "NEGATIVE": 0.14}


def test_transformer_analyzer_defends_against_incomplete_output(monkeypatch):
    class FakePipeline:
        def __call__(self, texts, batch_size):
            assert texts == ["一般"]
            assert batch_size == 16
            return [[{"label": "unknown", "score": 0.91}]]

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.transformer_analyzer.build_text_classification_pipeline",
        lambda *args, **kwargs: FakePipeline(),
    )

    analyzer = TransformerSentimentAnalyzer(
        model_name="fake-model",
        device="cpu",
        batch_size=16,
        label_map={},
    )
    result = analyzer.analyze("一般")

    assert result.raw_polarity == "NEUTRAL"
    assert result.raw_confidence == 1.0
    assert result.raw_probs == {"POSITIVE": 0.0, "NEUTRAL": 1.0, "NEGATIVE": 0.0}


def test_transformer_analyzer_init_times_out_fast(monkeypatch):
    def slow_pipeline(*args, **kwargs):
        time.sleep(0.2)
        return object()

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.transformer_analyzer.build_text_classification_pipeline",
        slow_pipeline,
    )

    try:
        TransformerSentimentAnalyzer(
            model_name="fake-model",
            device="cpu",
            batch_size=16,
            label_map={},
            init_timeout_seconds=0.05,
        )
    except RuntimeError as exc:
        assert "timed out" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected timeout")


def test_transformer_analyzer_inference_times_out_and_marks_unhealthy(monkeypatch):
    class SlowPipeline:
        def __call__(self, texts, batch_size):
            time.sleep(0.2)
            return [[{"label": "positive", "score": 0.9}]]

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.transformer_analyzer.build_text_classification_pipeline",
        lambda *args, **kwargs: SlowPipeline(),
    )

    analyzer = TransformerSentimentAnalyzer(
        model_name="fake-model",
        device="cpu",
        batch_size=16,
        label_map={"positive": "POSITIVE"},
        inference_timeout_seconds=0.05,
    )

    try:
        analyzer.analyze("真的很好看")
    except RuntimeError as exc:
        assert "timed out" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected timeout")

    try:
        analyzer.analyze("再次调用")
    except RuntimeError as exc:
        assert "unavailable" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected unhealthy analyzer")
