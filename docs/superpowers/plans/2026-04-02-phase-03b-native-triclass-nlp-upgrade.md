# Phase 03B Native Triclass NLP Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the NLP pipeline so the primary analyzer is natively three-class, calibration becomes lightweight, fallback sources are explicit, and existing result/report contracts remain stable.

**Architecture:** Keep the current FastAPI + Celery + SQLAlchemy Async + Redis boundaries. Move three-class responsibility into transformer configuration and analyzer normalization, keep `SnowNLP` as a unified-shape fallback path, and preserve downstream review/report fields so existing services and UI consumers continue to work.

**Tech Stack:** Python, FastAPI, SQLAlchemy Async, Celery, Redis, transformers, SnowNLP, pytest

---

## File Structure

- Modify: `backend/app/core/config.py`
  Purpose: expose a three-class-ready transformer configuration including model type, version, and label mapping.
- Modify: `backend/app/workers/nlp/analyzers/base.py`
  Purpose: keep raw analyzer contracts explicit and compatible with the worker pipeline.
- Modify: `backend/app/workers/nlp/analyzers/transformer_analyzer.py`
  Purpose: normalize native three-class transformer outputs and provide a defensive fallback path for malformed outputs.
- Modify: `backend/app/workers/nlp/calibration.py`
  Purpose: reduce rules to lightweight movie-domain calibration instead of synthetic neutral generation.
- Modify: `backend/app/workers/nlp/tasks.py`
  Purpose: build analyzers with explicit source metadata, preserve unified persistence, and mark fallback vs primary outputs.
- Create: `backend/app/workers/nlp/train_transformer.py`
  Purpose: reserve an offline training entry point for tri-class transformer fine-tuning.
- Create: `backend/app/workers/nlp/evaluate_transformer.py`
  Purpose: reserve an offline evaluation entry point for tri-class transformer checkpoints.
- Create: `backend/app/workers/nlp/training_data/README.md`
  Purpose: document expected offline training/evaluation data shape and label set.
- Modify: `backend/tests/test_nlp_models.py`
  Purpose: verify configuration defaults and model metadata stay aligned with the three-class design.
- Modify: `backend/tests/test_nlp_analyzer.py`
  Purpose: verify native three-class mapping, defensive normalization, and analyzer output shape.
- Modify: `backend/tests/test_nlp_calibration.py`
  Purpose: verify rules only provide lightweight calibration.
- Modify: `backend/tests/test_nlp_worker.py`
  Purpose: verify unified persistence and explicit model-version markers for primary and fallback flows.
- Modify: `backend/tests/test_nlp_api.py`
  Purpose: verify review/report-facing fields remain intact after version/source changes.

### Task 1: Expose Three-Class Model Configuration

**Files:**
- Modify: `backend/app/core/config.py`
- Test: `backend/tests/test_nlp_models.py`

- [ ] **Step 1: Write the failing config test**

```python
def test_triclass_nlp_settings_defaults_exposed():
    assert settings.nlp_analyzer_backend == "transformer"
    assert settings.nlp_transformer_model_name
    assert settings.nlp_transformer_model_type == "sequence_classification_3class"
    assert settings.nlp_transformer_model_version == "transformer:v2-3class"
    assert settings.nlp_transformer_batch_size == 16
    assert settings.nlp_transformer_device == "cpu"
    assert settings.nlp_transformer_label_map == {
        "LABEL_0": "NEGATIVE",
        "LABEL_1": "NEUTRAL",
        "LABEL_2": "POSITIVE",
        "negative": "NEGATIVE",
        "neutral": "NEUTRAL",
        "positive": "POSITIVE",
    }
```

- [ ] **Step 2: Run the config test to verify it fails**

Run: `pytest backend/tests/test_nlp_models.py::test_triclass_nlp_settings_defaults_exposed -v`
Expected: FAIL because the current settings only expose the binary-era transformer model name and do not define model type, model version, or label mapping.

- [ ] **Step 3: Add the three-class config surface**

```python
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="../.env.example",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    nlp_analyzer_backend: str = "transformer"
    nlp_transformer_model_name: str = "tabularisai/multilingual-sentiment-analysis"
    nlp_transformer_model_type: str = "sequence_classification_3class"
    nlp_transformer_model_version: str = "transformer:v2-3class"
    nlp_transformer_label_map: dict[str, str] = Field(
        default_factory=lambda: {
            "LABEL_0": "NEGATIVE",
            "LABEL_1": "NEUTRAL",
            "LABEL_2": "POSITIVE",
            "0": "NEGATIVE",
            "1": "NEUTRAL",
            "2": "POSITIVE",
            "negative": "NEGATIVE",
            "neutral": "NEUTRAL",
            "positive": "POSITIVE",
            "NEGATIVE": "NEGATIVE",
            "NEUTRAL": "NEUTRAL",
            "POSITIVE": "POSITIVE",
        }
    )
    nlp_transformer_batch_size: int = 16
    nlp_transformer_device: str = "cpu"
```

- [ ] **Step 4: Run the config test to verify it passes**

Run: `pytest backend/tests/test_nlp_models.py::test_triclass_nlp_settings_defaults_exposed -v`
Expected: PASS with the new settings surface exposed through `settings`.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/config.py backend/tests/test_nlp_models.py
git commit -m "feat: expose triclass transformer settings"
```

### Task 2: Rebuild The Transformer Analyzer Around Native Three-Class Output

**Files:**
- Modify: `backend/app/workers/nlp/analyzers/base.py`
- Modify: `backend/app/workers/nlp/analyzers/transformer_analyzer.py`
- Test: `backend/tests/test_nlp_analyzer.py`

- [ ] **Step 1: Write failing analyzer tests for native three-class mapping and malformed output defense**

```python
def test_transformer_analyzer_maps_native_triclass_output(monkeypatch):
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


def test_transformer_analyzer_defends_against_incomplete_output(monkeypatch):
    class FakePipeline:
        def __call__(self, texts, batch_size):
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
    assert result.raw_probs == {"POSITIVE": 0.0, "NEUTRAL": 1.0, "NEGATIVE": 0.0}
```

- [ ] **Step 2: Run the analyzer tests to verify they fail**

Run: `pytest backend/tests/test_nlp_analyzer.py::test_transformer_analyzer_maps_native_triclass_output backend/tests/test_nlp_analyzer.py::test_transformer_analyzer_defends_against_incomplete_output -v`
Expected: FAIL because the current analyzer constructor does not accept a label map and still manufactures neutral from remaining probability in the normal path.

- [ ] **Step 3: Update the raw-analyzer contract and implement tri-class normalization**

```python
from dataclasses import dataclass


@dataclass(slots=True)
class RawSentimentResult:
    raw_polarity: str
    raw_confidence: float
    raw_probs: dict[str, float]


class TransformerSentimentAnalyzer:
    def __init__(
        self,
        model_name: str,
        device: str = "cpu",
        batch_size: int = 16,
        label_map: dict[str, str] | None = None,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.label_map = {str(key): str(value).upper() for key, value in (label_map or {}).items()}
        self.pipeline = build_text_classification_pipeline(model_name=model_name, device=device)

    def _normalize_candidates(self, candidates: list[dict]) -> dict[str, float]:
        mapped = {"POSITIVE": 0.0, "NEUTRAL": 0.0, "NEGATIVE": 0.0}
        for item in candidates:
            raw_label = str(item.get("label", ""))
            polarity = self.label_map.get(raw_label, self.label_map.get(raw_label.lower(), ""))
            if polarity not in mapped:
                continue
            mapped[polarity] = max(mapped[polarity], float(item.get("score", 0.0)))

        total = sum(mapped.values())
        if total <= 0:
            return {"POSITIVE": 0.0, "NEUTRAL": 1.0, "NEGATIVE": 0.0}

        return {label: round(score / total, 4) for label, score in mapped.items()}

    def analyze(self, text: str) -> RawSentimentResult:
        outputs = self.pipeline([text], batch_size=self.batch_size)
        candidates = outputs[0] if outputs and isinstance(outputs[0], list) else outputs
        normalized = self._normalize_candidates(list(candidates or []))
        raw_polarity = max(normalized.items(), key=lambda item: item[1])[0]
        return RawSentimentResult(
            raw_polarity=raw_polarity,
            raw_confidence=round(normalized[raw_polarity], 4),
            raw_probs=normalized,
        )
```

- [ ] **Step 4: Run the analyzer tests to verify they pass**

Run: `pytest backend/tests/test_nlp_analyzer.py -v`
Expected: PASS with existing SnowNLP tests still green and the new transformer tests proving native three-class mapping.

- [ ] **Step 5: Commit**

```bash
git add backend/app/workers/nlp/analyzers/base.py backend/app/workers/nlp/analyzers/transformer_analyzer.py backend/tests/test_nlp_analyzer.py
git commit -m "feat: normalize native triclass transformer output"
```

### Task 3: Downgrade Calibration To Lightweight Business Correction

**Files:**
- Modify: `backend/app/workers/nlp/calibration.py`
- Test: `backend/tests/test_nlp_calibration.py`

- [ ] **Step 1: Write failing calibration tests that protect native neutral**

```python
def test_low_confidence_native_neutral_stays_neutral():
    result = calibrate_sentiment(
        text="演得还行，节奏也一般",
        rating_stars=3,
        raw_label="NEUTRAL",
        raw_probs={"POSITIVE": 0.31, "NEUTRAL": 0.42, "NEGATIVE": 0.27},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEUTRAL"
    assert result.adjusted_probs["NEUTRAL"] >= 0.4
    assert "confidence:protect_neutral" in result.rule_hits


def test_rules_do_not_hard_flip_clear_positive_to_neutral():
    result = calibrate_sentiment(
        text="氛围很到位，配乐也绝了",
        rating_stars=5,
        raw_label="POSITIVE",
        raw_probs={"POSITIVE": 0.78, "NEUTRAL": 0.12, "NEGATIVE": 0.10},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "POSITIVE"
    assert result.adjusted_probs["POSITIVE"] > result.adjusted_probs["NEUTRAL"]
```

- [ ] **Step 2: Run the calibration tests to verify they fail**

Run: `pytest backend/tests/test_nlp_calibration.py::test_low_confidence_native_neutral_stays_neutral backend/tests/test_nlp_calibration.py::test_rules_do_not_hard_flip_clear_positive_to_neutral -v`
Expected: FAIL because the current ruleset still boosts or suppresses neutral too aggressively for the new design.

- [ ] **Step 3: Implement lightweight calibration rules**

```python
def calibrate_sentiment(
    text: str,
    rating_stars: int | None,
    raw_label: str,
    raw_probs: dict[str, float],
    low_confidence_threshold: float,
) -> CalibrationResult:
    adjusted = _normalize_probs(raw_probs)
    rule_hits: list[str] = []
    confidence = max(adjusted.values() or [0.0])
    prob_gap = abs(adjusted["POSITIVE"] - adjusted["NEGATIVE"])

    if rating_stars in {4, 5}:
        _apply_delta(adjusted, "POSITIVE", 0.04)
        _apply_delta(adjusted, "NEGATIVE", -0.02)
        rule_hits.append("rating:high")
    elif rating_stars == 3:
        _apply_delta(adjusted, "NEUTRAL", 0.05)
        rule_hits.append("rating:mid")
    elif rating_stars in {1, 2}:
        _apply_delta(adjusted, "NEGATIVE", 0.04)
        _apply_delta(adjusted, "POSITIVE", -0.02)
        rule_hits.append("rating:low")

    if raw_label.upper() == "NEUTRAL" and confidence < low_confidence_threshold:
        _apply_delta(adjusted, "NEUTRAL", 0.06)
        rule_hits.append("confidence:protect_neutral")

    if "但是" in text or "不过" in text or "却" in text:
        _apply_delta(adjusted, "NEUTRAL", 0.03)
        rule_hits.append("contrast:rebalance")

    adjusted = _normalize_probs(adjusted)
    final_label = max(adjusted.items(), key=lambda item: item[1])[0]
    final_score = round(min(1.0, max(0.0, 0.5 + (adjusted["POSITIVE"] - adjusted["NEGATIVE"]) * 0.5)), 4)
    return CalibrationResult(
        final_label=final_label,
        final_score=final_score,
        confidence=round(adjusted[final_label], 4),
        rule_hits=rule_hits,
        adjusted_probs={label: round(score, 4) for label, score in adjusted.items()},
    )
```

- [ ] **Step 4: Run the calibration suite to verify it passes**

Run: `pytest backend/tests/test_nlp_calibration.py -v`
Expected: PASS with negative-pattern, movie-context, and neutral-protection scenarios all green.

- [ ] **Step 5: Commit**

```bash
git add backend/app/workers/nlp/calibration.py backend/tests/test_nlp_calibration.py
git commit -m "feat: reduce nlp calibration to lightweight correction"
```

### Task 4: Mark Primary And Fallback Sources In The Worker Pipeline

**Files:**
- Modify: `backend/app/workers/nlp/tasks.py`
- Test: `backend/tests/test_nlp_worker.py`

- [ ] **Step 1: Write failing worker tests for explicit model-version markers**

```python
assert processed.nlp_status == "DONE"
assert processed.nlp_model_version == "transformer:v2-3class"
assert json.loads(processed.nlp_rule_hits) == ["negation:not_like", "rating:low"]
assert json.loads(processed.nlp_keywords) == ["运镜", "配乐"]

assert review.nlp_status == "DONE"
assert review.nlp_model_version == "fallback:snownlp"
assert review.nlp_error_message is None
```

- [ ] **Step 2: Run the worker tests to verify they fail**

Run: `pytest backend/tests/test_nlp_worker.py -v`
Expected: FAIL because the current worker hardcodes `hybrid:{settings.nlp_analyzer_backend}` instead of persisting the real analyzer source/version.

- [ ] **Step 3: Return analyzer instances with explicit source metadata and persist them**

```python
class _SnowNlpRawAdapter:
    model_version = "fallback:snownlp"

    def __init__(self, analyzer: BaseSentimentAnalyzer) -> None:
        self.analyzer = analyzer

    def analyze(self, text: str) -> RawSentimentResult:
        result = self.analyzer.analyze(text)
        positive = float(result.score)
        negative = max(0.0, 1.0 - positive)
        neutral = max(0.0, 1.0 - abs(positive - 0.5) * 2)
        total = positive + neutral + negative
        mapped = {
            "POSITIVE": round(positive / total, 4) if total else 0.0,
            "NEUTRAL": round(neutral / total, 4) if total else 1.0,
            "NEGATIVE": round(negative / total, 4) if total else 0.0,
        }
        raw_polarity = max(mapped.items(), key=lambda item: item[1])[0]
        return RawSentimentResult(
            raw_polarity=raw_polarity,
            raw_confidence=round(mapped[raw_polarity], 4),
            raw_probs=mapped,
        )


def build_primary_analyzer():
    if settings.nlp_analyzer_backend == "transformer":
        try:
            analyzer = TransformerSentimentAnalyzer(
                model_name=settings.nlp_transformer_model_name,
                device=settings.nlp_transformer_device,
                batch_size=settings.nlp_transformer_batch_size,
                label_map=settings.nlp_transformer_label_map,
            )
            analyzer.model_version = settings.nlp_transformer_model_version
            return analyzer
        except Exception as exc:
            logger.warning("failed to init transformer analyzer, fallback to snownlp: %s", exc)
    return _SnowNlpRawAdapter(build_sentiment_analyzer())


review.nlp_model_version = getattr(analyzer, "model_version", "fallback:unknown")
```

- [ ] **Step 4: Run the worker tests to verify they pass**

Run: `pytest backend/tests/test_nlp_worker.py -v`
Expected: PASS with both primary and fallback flows persisting unified fields and distinct `nlp_model_version` values.

- [ ] **Step 5: Commit**

```bash
git add backend/app/workers/nlp/tasks.py backend/tests/test_nlp_worker.py
git commit -m "feat: persist explicit nlp analyzer source versions"
```

### Task 5: Add Offline Training And Evaluation Entry Points

**Files:**
- Create: `backend/app/workers/nlp/train_transformer.py`
- Create: `backend/app/workers/nlp/evaluate_transformer.py`
- Create: `backend/app/workers/nlp/training_data/README.md`
- Test: `backend/tests/test_nlp_models.py`

- [ ] **Step 1: Write failing tests for offline tooling contracts**

```python
from app.workers.nlp.evaluate_transformer import TRI_CLASS_LABELS, parse_prediction_rows
from app.workers.nlp.train_transformer import TRI_CLASS_LABELS as TRAIN_LABELS


def test_transformer_offline_tools_share_triclass_labels():
    assert TRAIN_LABELS == ("POSITIVE", "NEUTRAL", "NEGATIVE")
    assert TRI_CLASS_LABELS == ("POSITIVE", "NEUTRAL", "NEGATIVE")


def test_evaluate_transformer_rejects_unknown_labels():
    rows = [{"text": "一般", "label": "MIXED"}]
    try:
        parse_prediction_rows(rows)
    except ValueError as exc:
        assert "unknown label" in str(exc)
    else:
        raise AssertionError("expected parse_prediction_rows to reject invalid labels")
```

- [ ] **Step 2: Run the offline-tool tests to verify they fail**

Run: `pytest backend/tests/test_nlp_models.py::test_transformer_offline_tools_share_triclass_labels backend/tests/test_nlp_models.py::test_evaluate_transformer_rejects_unknown_labels -v`
Expected: FAIL because the offline transformer tooling files do not exist yet.

- [ ] **Step 3: Create minimal offline tooling and data documentation**

```python
# backend/app/workers/nlp/train_transformer.py
from pathlib import Path

TRI_CLASS_LABELS = ("POSITIVE", "NEUTRAL", "NEGATIVE")


def read_training_rows(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines()[1:]:
        text, label = raw_line.split(",", 1)
        label = label.strip().upper()
        if label not in TRI_CLASS_LABELS:
            raise ValueError(f"unknown label: {label}")
        rows.append({"text": text.strip(), "label": label})
    return rows


# backend/app/workers/nlp/evaluate_transformer.py
TRI_CLASS_LABELS = ("POSITIVE", "NEUTRAL", "NEGATIVE")


def parse_prediction_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    for row in rows:
        label = str(row["label"]).upper()
        if label not in TRI_CLASS_LABELS:
            raise ValueError(f"unknown label: {label}")
        normalized.append({"text": str(row["text"]), "label": label})
    return normalized
```

```markdown
# Transformer Training Data

CSV header:

`text,label`

Allowed labels:

- `POSITIVE`
- `NEUTRAL`
- `NEGATIVE`

Example rows:

`这部电影太震撼了,POSITIVE`
`整体能看但节奏偏慢,NEUTRAL`
`浪费时间，不推荐,NEGATIVE`
```

- [ ] **Step 4: Run the offline-tool tests to verify they pass**

Run: `pytest backend/tests/test_nlp_models.py -v`
Expected: PASS with config tests and offline-tooling contract tests green together.

- [ ] **Step 5: Commit**

```bash
git add backend/app/workers/nlp/train_transformer.py backend/app/workers/nlp/evaluate_transformer.py backend/app/workers/nlp/training_data/README.md backend/tests/test_nlp_models.py
git commit -m "feat: add offline triclass transformer tooling"
```

### Task 6: Reconfirm Review And Report Contract Compatibility

**Files:**
- Modify: `backend/tests/test_nlp_api.py`
- Modify: `backend/tests/test_mock_api.py`

- [ ] **Step 1: Write or update failing API assertions for new source markers**

```python
assert reviews[0]["nlp_model_version"] == "transformer:v2-3class"
assert reviews[1]["nlp_model_version"] in {"fallback:snownlp", "transformer:v2-3class"}
assert set(reviews[0].keys()) == {
    "id",
    "author",
    "rating_stars",
    "content",
    "nlp_status",
    "nlp_polarity",
    "nlp_score",
    "nlp_confidence",
    "nlp_keywords",
    "nlp_rule_hits",
    "nlp_model_version",
    "nlp_analyzed_at",
    "nlp_error_message",
}
```

- [ ] **Step 2: Run the API compatibility tests to verify they fail**

Run: `pytest backend/tests/test_nlp_api.py backend/tests/test_mock_api.py -v`
Expected: FAIL because the existing test fixtures and assertions still expect `hybrid:transformer` / `hybrid:snownlp`.

- [ ] **Step 3: Update the API fixtures to the new version markers without changing payload shape**

```python
Review(
    movie_id=movie.id,
    author="A",
    content="正向评论",
    rating_stars=5,
    nlp_status="DONE",
    nlp_polarity="POSITIVE",
    nlp_score=0.91,
    nlp_confidence=0.93,
    nlp_model_version="transformer:v2-3class",
    nlp_rule_hits='["rating:high"]',
    nlp_keywords='["演技","配乐"]',
)

Review(
    movie_id=movie.id,
    author="E",
    content="同一时间戳评论",
    rating_stars=4,
    nlp_status="DONE",
    nlp_polarity="NEGATIVE",
    nlp_score=0.2,
    nlp_confidence=0.84,
    nlp_model_version="fallback:snownlp",
    nlp_rule_hits='["contrast:after_turn_negative"]',
    nlp_keywords='["拖沓","配乐"]',
)
```

- [ ] **Step 4: Run the API compatibility tests to verify they pass**

Run: `pytest backend/tests/test_nlp_api.py backend/tests/test_mock_api.py -v`
Expected: PASS with unchanged response envelopes and stable review/report field consumption.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_nlp_api.py backend/tests/test_mock_api.py
git commit -m "test: align nlp api contracts with triclass model versions"
```

### Task 7: Final Verification For Phase 03B

**Files:**
- Modify: `docs/superpowers/plans/2026-04-02-phase-03b-native-triclass-nlp-upgrade.md`

- [ ] **Step 1: Run the focused NLP backend test suite**

Run: `pytest backend/tests/test_nlp_models.py backend/tests/test_nlp_analyzer.py backend/tests/test_nlp_calibration.py backend/tests/test_nlp_worker.py backend/tests/test_nlp_api.py backend/tests/test_mock_api.py -v`
Expected: PASS across config, analyzer, calibration, worker, and compatibility coverage.

- [ ] **Step 2: Run a fallback-focused regression subset**

Run: `pytest backend/tests/test_nlp_analyzer.py::test_analyzer_falls_back_when_domain_model_is_missing backend/tests/test_nlp_worker.py::test_process_movie_reviews_can_reprocess_failed_rows -v`
Expected: PASS after updating assertions to the explicit fallback source marker.

- [ ] **Step 3: Perform manual worker-path verification when model runtime is available**

Run:

```bash
curl -X POST http://localhost:8000/api/v1/nlp/movies/<movie_id>/analyze -H "Content-Type: application/json" -d "{\"batch_size\": 50, \"reprocess_failed\": false}"
curl http://localhost:8000/api/v1/nlp/movies/<movie_id>/results?limit=20
curl http://localhost:8000/api/v1/reports/movies/<movie_id>/sentiment
```

Expected:

- review rows contain `POSITIVE`, `NEUTRAL`, and `NEGATIVE`
- at least one `NEUTRAL` review can arrive from native model output rather than residual repair
- `nlp_keywords`, `nlp_rule_hits`, `nlp_model_version`, and `nlp_confidence` remain present
- fallback paths still return the same response structure

- [ ] **Step 4: Update this plan file with verification notes if reality differs**

```markdown
- Record the exact failing command, missing model, or unavailable runtime if manual verification cannot be completed in the current environment.
```

## Verification Notes

- 2026-04-02: Automated verification completed with
  `python -m pytest tests/test_nlp_models.py tests/test_nlp_analyzer.py tests/test_nlp_calibration.py tests/test_nlp_worker.py tests/test_nlp_api.py tests/test_mock_api.py -v`
  and the focused fallback subset
  `python -m pytest tests/test_nlp_analyzer.py::test_analyzer_falls_back_when_domain_model_is_missing tests/test_nlp_worker.py::test_process_movie_reviews_can_reprocess_failed_rows -v`.
- 2026-04-02: Manual API verification against `http://localhost:8000` successfully queued and completed job `1d8f7de0-c3b5-4286-b00d-cb862be8177e` for `movie_id=6`.
- 2026-04-02: Live result payloads still exposed `nlp_model_version="hybrid:transformer"` on freshly processed rows, which indicates the currently running NLP worker has not yet been restarted with the Phase 03B code in this workspace. This is an environment/runtime refresh issue rather than an automated-test failure in the checked-in code.
