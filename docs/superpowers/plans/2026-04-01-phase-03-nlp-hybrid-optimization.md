# Phase 03 NLP Hybrid Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade Phase 3 sentiment analysis from `SnowNLP + light bias rules` to a Hybrid pipeline with `Transformer` primary classification, calibration rules, weak star supervision, and backend-driven polarity filtering in the NLP results drawer.

**Architecture:** Keep the existing FastAPI control plane, Celery worker orchestration, and Jieba keyword extraction. Replace the core sentiment scoring path with a testable pipeline: normalize text -> run Transformer inference -> apply calibration rules -> persist standardized sentiment metadata -> expose filtered results to the frontend.

**Tech Stack:** FastAPI, SQLAlchemy Async, Celery, Redis, Jieba, SnowNLP fallback, Transformers, Torch, Vue 3, Element Plus, Axios, Vitest, Pytest.

---

## File Structure And Responsibilities

- Backend config and schema:
  - Modify: `backend/requirements.txt`
  - Modify: `.env.example`
  - Modify: `backend/app/core/config.py`
  - Modify: `backend/app/models/review.py`
  - Modify: `backend/app/db/schema_sync.py`
  - Test: `backend/tests/test_nlp_models.py`
- Backend NLP engine:
  - Create: `backend/app/workers/nlp/text_normalizer.py`
  - Create: `backend/app/workers/nlp/calibration.py`
  - Create: `backend/app/workers/nlp/analyzers/transformer_analyzer.py`
  - Modify: `backend/app/workers/nlp/analyzers/base.py`
  - Modify: `backend/app/workers/nlp/analyzers/snownlp_analyzer.py`
  - Modify: `backend/app/workers/nlp/tasks.py`
  - Test: `backend/tests/test_nlp_analyzer.py`
  - Create: `backend/tests/test_nlp_calibration.py`
- Backend API and results:
  - Modify: `backend/app/services/nlp_results_service.py`
  - Modify: `backend/app/api/routes/nlp.py`
  - Modify: `backend/app/schemas/nlp.py`
  - Test: `backend/tests/test_nlp_api.py`
- Frontend:
  - Modify: `frontend/src/api/nlp.js`
  - Modify: `frontend/src/components/nlp/NlpResultsDrawer.vue`
  - Modify: `frontend/src/views/NlpView.vue`
  - Modify: `frontend/src/tests/nlp-api.spec.js`
  - Modify: `frontend/src/tests/nlp-view.spec.js`
- Docs:
  - Modify: `docs/PM_NLP_PHASE03_GUIDE.md`

## Task 1: Add Hybrid NLP Config And Review Metadata Fields

**Files:**
- Modify: `backend/requirements.txt`
- Modify: `.env.example`
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/models/review.py`
- Modify: `backend/app/db/schema_sync.py`
- Test: `backend/tests/test_nlp_models.py`

- [ ] **Step 1: Write the failing test for hybrid config and new review columns**

```python
from app.core.config import settings
from app.db.base import Base
from app.models import Review  # noqa: F401


def test_hybrid_nlp_settings_defaults_exposed():
    assert settings.nlp_analyzer_backend == "transformer"
    assert settings.nlp_transformer_model_name
    assert settings.nlp_transformer_batch_size == 16
    assert settings.nlp_transformer_device == "cpu"
    assert settings.nlp_low_confidence_threshold == 0.6


def test_reviews_table_has_hybrid_tracking_columns():
    review_table = Base.metadata.tables["reviews"]
    assert {"nlp_confidence", "nlp_model_version", "nlp_rule_hits"}.issubset(
        set(review_table.c.keys())
    )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && pytest tests/test_nlp_models.py -v`
Expected: FAIL because the hybrid settings and review columns are missing.

- [ ] **Step 3: Add minimal runtime settings, dependency pins, and schema sync**

```python
class Settings(BaseSettings):
    ...
    nlp_analyzer_backend: str = "transformer"
    nlp_transformer_model_name: str = "uer/roberta-base-finetuned-jd-binary-chinese"
    nlp_transformer_batch_size: int = 16
    nlp_transformer_device: str = "cpu"
    nlp_low_confidence_threshold: float = 0.6
```

```python
class Review(Base):
    ...
    nlp_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    nlp_model_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    nlp_rule_hits: Mapped[str | None] = mapped_column(Text, nullable=True)
```

```python
REVIEW_COLUMN_SQL: tuple[tuple[str, str], ...] = (
    ...
    ("nlp_confidence", "ALTER TABLE reviews ADD COLUMN nlp_confidence FLOAT NULL"),
    ("nlp_model_version", "ALTER TABLE reviews ADD COLUMN nlp_model_version VARCHAR(255) NULL"),
    ("nlp_rule_hits", "ALTER TABLE reviews ADD COLUMN nlp_rule_hits TEXT NULL"),
)
```

- [ ] **Step 4: Re-run the models test**

Run: `cd backend && pytest tests/test_nlp_models.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/requirements.txt .env.example backend/app/core/config.py backend/app/models/review.py backend/app/db/schema_sync.py backend/tests/test_nlp_models.py
git commit -m "feat: add hybrid nlp settings and review metadata"
```

## Task 2: Build The Transformer And Calibration Pipeline

**Files:**
- Create: `backend/app/workers/nlp/text_normalizer.py`
- Create: `backend/app/workers/nlp/calibration.py`
- Create: `backend/app/workers/nlp/analyzers/transformer_analyzer.py`
- Modify: `backend/app/workers/nlp/analyzers/base.py`
- Modify: `backend/app/workers/nlp/analyzers/snownlp_analyzer.py`
- Test: `backend/tests/test_nlp_analyzer.py`
- Create: `backend/tests/test_nlp_calibration.py`

- [ ] **Step 1: Write the failing tests for normalization, calibration, and transformer mapping**

```python
from app.workers.nlp.calibration import calibrate_sentiment


def test_negative_patterns_push_result_to_negative():
    result = calibrate_sentiment(
        text="真的不喜欢，不好看，没感觉",
        rating_stars=2,
        raw_label="NEUTRAL",
        raw_probs={"POSITIVE": 0.1, "NEUTRAL": 0.6, "NEGATIVE": 0.3},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEGATIVE"
    assert "negation:not_like" in result.rule_hits
```

```python
from app.workers.nlp.analyzers.transformer_analyzer import TransformerSentimentAnalyzer


def test_transformer_analyzer_maps_pipeline_output(monkeypatch):
    class FakePipeline:
        def __call__(self, texts, batch_size):
            return [[
                {"label": "positive", "score": 0.82},
                {"label": "neutral", "score": 0.11},
                {"label": "negative", "score": 0.07},
            ]]

    monkeypatch.setattr(
        "app.workers.nlp.analyzers.transformer_analyzer.build_text_classification_pipeline",
        lambda *args, **kwargs: FakePipeline(),
    )

    analyzer = TransformerSentimentAnalyzer(model_name="fake-model", device="cpu", batch_size=16)
    result = analyzer.analyze("真的很好看")
    assert result.raw_polarity == "POSITIVE"
    assert result.raw_confidence == 0.82
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && pytest tests/test_nlp_calibration.py tests/test_nlp_analyzer.py -v`
Expected: FAIL because the new pipeline modules do not exist.

- [ ] **Step 3: Implement the analyzer contract, text normalizer, and calibration layer**

```python
@dataclass(slots=True)
class RawSentimentResult:
    raw_polarity: str
    raw_confidence: float
    raw_probs: dict[str, float]
```

```python
def normalize_review_text(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.strip())
    return re.sub(r"[!！?？~]{2,}", "！", normalized)
```

```python
def calibrate_sentiment(text, rating_stars, raw_label, raw_probs, low_confidence_threshold):
    adjusted = dict(raw_probs)
    ...
    if "不喜欢" in text:
        adjusted["NEGATIVE"] += 0.22
    if any(term in text for term in ["恐怖", "血腥"]) and "到位" in text:
        adjusted["POSITIVE"] += 0.2
    if rating_stars in {1, 2}:
        adjusted["NEGATIVE"] += 0.08
    ...
```

- [ ] **Step 4: Implement the transformer analyzer and keep SnowNLP as fallback**

```python
def build_text_classification_pipeline(model_name: str, device: str):
    device_id = -1 if device == "cpu" else 0
    return pipeline(
        "text-classification",
        model=model_name,
        tokenizer=model_name,
        top_k=None,
        device=device_id,
    )
```

```python
class TransformerSentimentAnalyzer:
    def analyze(self, text: str) -> RawSentimentResult:
        outputs = self.pipeline([text], batch_size=self.batch_size)[0]
        mapped = {"POSITIVE": 0.0, "NEUTRAL": 0.0, "NEGATIVE": 0.0}
        for item in outputs:
            mapped[item["label"].upper()] = float(item["score"])
        raw_polarity = max(mapped.items(), key=lambda item: item[1])[0]
        return RawSentimentResult(
            raw_polarity=raw_polarity,
            raw_confidence=round(mapped[raw_polarity], 4),
            raw_probs={label: round(score, 4) for label, score in mapped.items()},
        )
```

- [ ] **Step 5: Re-run the analyzer tests**

Run: `cd backend && pytest tests/test_nlp_calibration.py tests/test_nlp_analyzer.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/app/workers/nlp/text_normalizer.py backend/app/workers/nlp/calibration.py backend/app/workers/nlp/analyzers/base.py backend/app/workers/nlp/analyzers/transformer_analyzer.py backend/app/workers/nlp/analyzers/snownlp_analyzer.py backend/tests/test_nlp_analyzer.py backend/tests/test_nlp_calibration.py
git commit -m "feat: add hybrid sentiment inference and calibration"
```

## Task 3: Integrate Hybrid Sentiment Persistence In The NLP Worker

**Files:**
- Modify: `backend/app/workers/nlp/tasks.py`
- Test: `backend/tests/test_nlp_worker.py`

- [ ] **Step 1: Write the failing worker test for hybrid persistence**

```python
async def test_process_movie_reviews_persists_hybrid_metadata(monkeypatch):
    class FakeAnalyzer:
        def analyze(self, text):
            return RawSentimentResult(
                raw_polarity="NEUTRAL",
                raw_confidence=0.52,
                raw_probs={"POSITIVE": 0.18, "NEUTRAL": 0.52, "NEGATIVE": 0.30},
            )

    monkeypatch.setattr("app.workers.nlp.tasks.build_primary_analyzer", lambda: FakeAnalyzer())
    ...
    assert processed.nlp_polarity == "NEGATIVE"
    assert processed.nlp_confidence is not None
    assert processed.nlp_model_version == "hybrid:transformer"
```

- [ ] **Step 2: Run the worker test to verify it fails**

Run: `cd backend && pytest tests/test_nlp_worker.py -v`
Expected: FAIL because the worker only stores the old fields.

- [ ] **Step 3: Refactor the worker to normalize text, run primary inference, calibrate, and persist metadata**

```python
def build_primary_analyzer():
    if settings.nlp_analyzer_backend == "transformer":
        return TransformerSentimentAnalyzer(
            model_name=settings.nlp_transformer_model_name,
            device=settings.nlp_transformer_device,
            batch_size=settings.nlp_transformer_batch_size,
        )
    return build_sentiment_analyzer()
```

```python
normalized = normalize_review_text(review.content)
raw_result = analyzer.analyze(normalized)
calibration = calibrate_sentiment(
    text=normalized,
    rating_stars=review.rating_stars,
    raw_label=raw_result.raw_polarity,
    raw_probs=raw_result.raw_probs,
    low_confidence_threshold=settings.nlp_low_confidence_threshold,
)
review.nlp_score = calibration.final_score
review.nlp_polarity = calibration.final_label
review.nlp_confidence = calibration.confidence
review.nlp_model_version = f"hybrid:{settings.nlp_analyzer_backend}"
review.nlp_rule_hits = json.dumps(calibration.rule_hits, ensure_ascii=False)
```

- [ ] **Step 4: Re-run the worker tests**

Run: `cd backend && pytest tests/test_nlp_worker.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/workers/nlp/tasks.py backend/tests/test_nlp_worker.py
git commit -m "feat: persist hybrid nlp inference metadata"
```

## Task 4: Add Filtered Results Support In The API Layer

**Files:**
- Modify: `backend/app/services/nlp_results_service.py`
- Modify: `backend/app/api/routes/nlp.py`
- Modify: `backend/app/schemas/nlp.py`
- Test: `backend/tests/test_nlp_api.py`

- [ ] **Step 1: Write the failing API test for polarity and status filters**

```python
def test_movie_results_endpoint_filters_by_polarity_and_status():
    ...
    response = client.get(
        f"/api/v1/nlp/movies/{movie_id}/results?limit=10&polarity=NEGATIVE&status=DONE"
    )
    body = response.json()
    assert response.status_code == 200
    assert len(body["data"]["reviews"]) == 1
    assert body["data"]["reviews"][0]["nlp_polarity"] == "NEGATIVE"
```

- [ ] **Step 2: Run the API tests to verify they fail**

Run: `cd backend && pytest tests/test_nlp_api.py -v`
Expected: FAIL because the results endpoint only supports `limit`.

- [ ] **Step 3: Add the filter schema and query support**

```python
class NlpResultsQuery(BaseModel):
    polarity: str | None = None
    status: str | None = None
    limit: int = 50
```

```python
review_query = (
    select(Review)
    .where(Review.movie_id == movie_id)
    .order_by(Review.nlp_analyzed_at.desc(), Review.id.desc())
)
if polarity:
    review_query = review_query.where(Review.nlp_polarity == polarity)
if status:
    review_query = review_query.where(Review.nlp_status == status)
reviews = list(await session.scalars(review_query.limit(limit)))
```

```python
@router.get("/movies/{movie_id}/results")
async def movie_results(
    movie_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    polarity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
):
    ...
```

- [ ] **Step 4: Re-run the API tests**

Run: `cd backend && pytest tests/test_nlp_api.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/nlp_results_service.py backend/app/api/routes/nlp.py backend/app/schemas/nlp.py backend/tests/test_nlp_api.py
git commit -m "feat: support filtered nlp results queries"
```

## Task 5: Add Drawer Filters And Hybrid Metadata To The Frontend

**Files:**
- Modify: `frontend/src/api/nlp.js`
- Modify: `frontend/src/components/nlp/NlpResultsDrawer.vue`
- Modify: `frontend/src/views/NlpView.vue`
- Modify: `frontend/src/tests/nlp-api.spec.js`
- Modify: `frontend/src/tests/nlp-view.spec.js`

- [ ] **Step 1: Write the failing frontend tests for filtered result requests**

```javascript
it("requests filtered movie results", async () => {
  apiClient.get.mockResolvedValueOnce({ data: { data: { reviews: [] } } });
  await fetchNlpMovieResults(3, { limit: 20, polarity: "NEGATIVE", status: "DONE" });
  expect(apiClient.get).toHaveBeenCalledWith("/nlp/movies/3/results", {
    params: { limit: 20, polarity: "NEGATIVE", status: "DONE" }
  });
});
```

```javascript
it("reloads filtered movie results when the drawer filter changes", async () => {
  ...
  await wrapper.vm.handleResultsFilterChange({ polarity: "NEGATIVE", status: "DONE" });
  expect(fetchNlpMovieResults).toHaveBeenLastCalledWith(1, {
    limit: 50,
    polarity: "NEGATIVE",
    status: "DONE"
  });
});
```

- [ ] **Step 2: Run the frontend tests to verify they fail**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-api.spec.js src/tests/nlp-view.spec.js`
Expected: FAIL because the current helper only sends `limit` and the view has no filter state.

- [ ] **Step 3: Update the API helper and drawer UI**

```javascript
export async function fetchNlpMovieResults(
  movieId,
  { limit = 50, polarity = "", status = "" } = {}
) {
  const params = { limit };
  if (polarity) params.polarity = polarity;
  if (status) params.status = status;
  const response = await apiClient.get(`/nlp/movies/${movieId}/results`, { params });
  return response.data.data;
}
```

```vue
<el-radio-group :model-value="filters.polarity" @change="(value) => emitFilter({ polarity: value })">
  <el-radio-button label="">全部情绪</el-radio-button>
  <el-radio-button label="POSITIVE">正向</el-radio-button>
  <el-radio-button label="NEUTRAL">中性</el-radio-button>
  <el-radio-button label="NEGATIVE">消极</el-radio-button>
</el-radio-group>
```

- [ ] **Step 4: Wire the filter state through the page**

```javascript
const resultsFilters = reactive({ polarity: "", status: "" });

async function handleResultsFilterChange(nextFilters) {
  resultsFilters.polarity = nextFilters.polarity ?? "";
  resultsFilters.status = nextFilters.status ?? "";
  if (selectedMovieId.value) {
    await loadResults(selectedMovieId.value);
  }
}
```

- [ ] **Step 5: Re-run the frontend tests**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-api.spec.js src/tests/nlp-view.spec.js`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/nlp.js frontend/src/components/nlp/NlpResultsDrawer.vue frontend/src/views/NlpView.vue frontend/src/tests/nlp-api.spec.js frontend/src/tests/nlp-view.spec.js
git commit -m "feat: add nlp results polarity filters"
```

## Task 6: Update PM Guide And Verify The Hybrid Flow

**Files:**
- Modify: `docs/PM_NLP_PHASE03_GUIDE.md`

- [ ] **Step 1: Document the on-demand worker startup flow**

````md
## 1. 启动基础服务

```bash
docker compose up -d --build mysql redis backend frontend
```

## 2. 仅在分析时启动 NLP Worker

```bash
docker compose up -d --build celery-worker
```

说明：

- Worker 不需要常驻
- 分析完成后可执行 `docker compose stop celery-worker`
````

- [ ] **Step 2: Run the targeted backend verification**

Run: `cd backend && pytest tests/test_nlp_models.py tests/test_nlp_calibration.py tests/test_nlp_analyzer.py tests/test_nlp_worker.py tests/test_nlp_api.py -v`
Expected: PASS

- [ ] **Step 3: Run the targeted frontend verification**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-api.spec.js src/tests/nlp-view.spec.js src/tests/views.spec.js`
Expected: PASS

- [ ] **Step 4: Verify the worker imports the transformer stack**

Run: `cd backend && python -c "from app.workers.nlp.analyzers.transformer_analyzer import TransformerSentimentAnalyzer; print('ok')"`
Expected: Prints `ok`

- [ ] **Step 5: Commit**

```bash
git add docs/PM_NLP_PHASE03_GUIDE.md
git commit -m "docs: update phase 03 guide for hybrid nlp flow"
```

## Self-Review

- Spec coverage:
  - Hybrid classification: Task 2 and Task 3
  - Rule calibration and star weak supervision: Task 2 and Task 3
  - Results filtering: Task 4 and Task 5
  - On-demand worker operation: Task 6
- Placeholder scan:
  - No `TODO`, `TBD`, or “implement later” markers remain
- Type consistency:
  - `nlp_confidence`, `nlp_model_version`, `nlp_rule_hits` are introduced in schema, worker persistence, API response, and frontend flow
