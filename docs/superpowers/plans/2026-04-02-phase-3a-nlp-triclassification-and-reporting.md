# Phase 3A NLP Triclassification And Reporting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the NLP backend pipeline so movie reviews reliably produce `POSITIVE / NEUTRAL / NEGATIVE` business results and expose report-ready aggregation data without breaking existing API envelopes or the current NLP drawer flow.

**Architecture:** Keep the existing FastAPI + SQLAlchemy Async + Celery + Redis boundaries and retain the `Transformer` primary analyzer with `SnowNLP` fallback. Move tri-classification responsibility into a richer calibration layer, then extend result/report services so review-level and movie-level NLP data are returned through stable backend contracts.

**Tech Stack:** FastAPI, SQLAlchemy Async, Celery, Redis, pytest, Vue 3, Element Plus

---

### Task 1: Rework Calibration Into Stable Triclassification

**Files:**
- Modify: `backend/app/workers/nlp/calibration.py`
- Test: `backend/tests/test_nlp_calibration.py`

- [ ] **Step 1: Write failing calibration tests for neutral-friendly rules**

```python
def test_close_probabilities_and_mid_rating_stay_neutral():
    result = calibrate_sentiment(
        text="演得还行，但是节奏有点慢，整体算中规中矩",
        rating_stars=3,
        raw_label="POSITIVE",
        raw_probs={"POSITIVE": 0.43, "NEUTRAL": 0.17, "NEGATIVE": 0.40},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEUTRAL"
    assert 0.4 <= result.final_score <= 0.6
    assert "balance:close_probs" in result.rule_hits


def test_low_confidence_is_not_forced_into_positive_or_negative():
    result = calibrate_sentiment(
        text="能看，但也就那样",
        rating_stars=3,
        raw_label="POSITIVE",
        raw_probs={"POSITIVE": 0.36, "NEUTRAL": 0.28, "NEGATIVE": 0.36},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEUTRAL"
    assert "confidence:low_supports_neutral" in result.rule_hits
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest backend/tests/test_nlp_calibration.py -v`
Expected: FAIL because the current calibration biases results toward positive/negative and does not emit the new rule hits.

- [ ] **Step 3: Implement tri-classification evidence rules**

```python
prob_gap = abs(adjusted["POSITIVE"] - adjusted["NEGATIVE"])
if prob_gap <= 0.12:
    _apply_delta(adjusted, "NEUTRAL", 0.18)
    rule_hits.append("balance:close_probs")

if rating_stars == 3:
    _apply_delta(adjusted, "NEUTRAL", 0.12)
    rule_hits.append("rating:mid")

if low_confidence and prob_gap <= 0.18:
    _apply_delta(adjusted, "NEUTRAL", 0.16)
    rule_hits.append("confidence:low_supports_neutral")
```

- [ ] **Step 4: Map `final_score` to a business score centered on neutral**

```python
sentiment_balance = adjusted["POSITIVE"] - adjusted["NEGATIVE"]
neutral_anchor = adjusted["NEUTRAL"] * 0.5
final_score = round(min(1.0, max(0.0, 0.5 + sentiment_balance * 0.5 + (neutral_anchor - 0.25))), 4)
```

- [ ] **Step 5: Run tests to verify calibration passes**

Run: `pytest backend/tests/test_nlp_calibration.py -v`
Expected: PASS with neutral, positive, and negative calibration scenarios covered.

- [ ] **Step 6: Commit**

```bash
git add backend/app/workers/nlp/calibration.py backend/tests/test_nlp_calibration.py
git commit -m "feat: stabilize nlp tri-classification calibration"
```

### Task 2: Preserve Unified Review-Level Result Structure In Worker Output

**Files:**
- Modify: `backend/app/workers/nlp/tasks.py`
- Test: `backend/tests/test_nlp_worker.py`

- [ ] **Step 1: Write failing worker tests for unified metadata**

```python
assert processed.nlp_status == "DONE"
assert processed.nlp_polarity in {"POSITIVE", "NEUTRAL", "NEGATIVE"}
assert processed.nlp_confidence is not None
assert json.loads(processed.nlp_rule_hits)
assert processed.nlp_model_version.startswith("hybrid:")
```

- [ ] **Step 2: Run tests to verify the worker contract fails where needed**

Run: `pytest backend/tests/test_nlp_worker.py -v`
Expected: FAIL if the worker is not yet persisting the expanded business structure consistently across primary and fallback analyzer paths.

- [ ] **Step 3: Ensure transformer and SnowNLP fallback both flow through the same calibration payload**

```python
raw_result = analyzer.analyze(normalized_text)
calibration = calibrate_sentiment(
    text=normalized_text,
    rating_stars=review.rating_stars,
    raw_label=raw_result.raw_polarity,
    raw_probs=raw_result.raw_probs,
    low_confidence_threshold=settings.nlp_low_confidence_threshold,
)
```

- [ ] **Step 4: Persist full review-level business metadata**

```python
review.nlp_score = calibration.final_score
review.nlp_polarity = calibration.final_label
review.nlp_confidence = calibration.confidence
review.nlp_rule_hits = json.dumps(calibration.rule_hits, ensure_ascii=False)
review.nlp_keywords = json.dumps(keywords, ensure_ascii=False)
review.nlp_model_version = f"hybrid:{settings.nlp_analyzer_backend}"
review.nlp_analyzed_at = _utcnow()
```

- [ ] **Step 5: Run tests to verify worker persistence passes**

Run: `pytest backend/tests/test_nlp_worker.py -v`
Expected: PASS with persisted metadata and fallback-path consistency verified.

- [ ] **Step 6: Commit**

```bash
git add backend/app/workers/nlp/tasks.py backend/tests/test_nlp_worker.py
git commit -m "feat: persist unified nlp business result metadata"
```

### Task 3: Extend Result Service For Sorting, Filtering, And Report-Ready Aggregation

**Files:**
- Modify: `backend/app/services/nlp_results_service.py`
- Modify: `backend/app/schemas/nlp.py`
- Modify: `backend/app/api/routes/nlp.py`
- Test: `backend/tests/test_nlp_api.py`

- [ ] **Step 1: Write failing API tests for richer result payloads**

```python
assert body["data"]["summary"]["sentiment_distribution"]["neutral"] == 1
assert body["data"]["summary"]["keyword_stats"][0]["keyword"] == "演技"
assert "representative_reviews" in body["data"]["summary"]
assert body["data"]["filters"]["sort_by"] == "nlp_score"
```

- [ ] **Step 2: Run tests to verify the current results endpoint lacks those fields**

Run: `pytest backend/tests/test_nlp_api.py -v`
Expected: FAIL because the endpoint currently returns only base summary counts and a flat review list.

- [ ] **Step 3: Add query schema and route parameters for extensible filtering**

```python
class NlpResultsQuery(BaseModel):
    polarity: str | None = None
    status: str | None = None
    limit: int = 50
    sort_by: str = "nlp_analyzed_at"
    sort_order: str = "desc"
    score_min: float | None = None
    score_max: float | None = None
```

- [ ] **Step 4: Return both summary-level aggregation and review details**

```python
return {
    "movie": {...},
    "filters": {...},
    "summary": {
        ...,
        "sentiment_distribution": distribution,
        "keyword_stats": keyword_stats,
        "wordcloud": wordcloud_items,
        "representative_reviews": representative_reviews,
        "score_buckets": score_buckets,
    },
    "reviews": review_items,
}
```

- [ ] **Step 5: Implement server-side sorting and score range filters**

```python
if score_min is not None:
    review_query = review_query.where(Review.nlp_score >= score_min)
if score_max is not None:
    review_query = review_query.where(Review.nlp_score <= score_max)

sort_column = {
    "nlp_score": Review.nlp_score,
    "rating_stars": Review.rating_stars,
    "nlp_analyzed_at": Review.nlp_analyzed_at,
}.get(sort_by, Review.nlp_analyzed_at)
review_query = review_query.order_by(sort_column.desc(), Review.id.desc())
```

- [ ] **Step 6: Run tests to verify results contract passes**

Run: `pytest backend/tests/test_nlp_api.py -v`
Expected: PASS with summary/review separation, new aggregate fields, and sorting/filtering behavior covered.

- [ ] **Step 7: Commit**

```bash
git add backend/app/services/nlp_results_service.py backend/app/schemas/nlp.py backend/app/api/routes/nlp.py backend/tests/test_nlp_api.py
git commit -m "feat: enrich nlp results contract for reporting"
```

### Task 4: Replace Mock Reports Endpoints With Real NLP Aggregations

**Files:**
- Modify: `backend/app/api/routes/reports.py`
- Modify: `backend/tests/test_mock_api.py`
- Test: `backend/tests/test_nlp_api.py`

- [ ] **Step 1: Write failing report endpoint tests for real data**

```python
response = client.get(f"/api/v1/reports/movies/{movie_id}/sentiment")
body = response.json()
assert body["data"]["positive"] == 40.0
assert body["data"]["neutral"] == 40.0
assert body["data"]["negative"] == 20.0
```

- [ ] **Step 2: Run tests to verify current mock routes fail**

Run: `pytest backend/tests/test_mock_api.py -v`
Expected: FAIL because `/reports` currently ignores database state and always returns mock payloads.

- [ ] **Step 3: Wire reports routes to the NLP results aggregation service**

```python
summary = await nlp_results_service.get_movie_results(session, movie_id, limit=20)
return {"code": 200, "message": "success", "data": summary["summary"]["sentiment_distribution"]}
```

- [ ] **Step 4: Return real wordcloud data**

```python
return {"code": 200, "message": "success", "data": summary["summary"]["wordcloud"]}
```

- [ ] **Step 5: Run tests to verify reports routes are backed by real aggregates**

Run: `pytest backend/tests/test_mock_api.py backend/tests/test_nlp_api.py -v`
Expected: PASS with `/reports` consuming real NLP aggregation output.

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/routes/reports.py backend/tests/test_mock_api.py backend/tests/test_nlp_api.py
git commit -m "feat: back reports endpoints with nlp aggregates"
```

### Task 5: Make Minimal Frontend Compatibility Updates For Richer Result Payloads

**Files:**
- Modify: `frontend/src/api/nlp.js`
- Modify: `frontend/src/views/NlpView.vue`
- Modify: `frontend/src/components/nlp/NlpResultsDrawer.vue`

- [ ] **Step 1: Update result-query client to pass through new filters**

```javascript
export async function fetchNlpMovieResults(
  movieId,
  { limit = 50, polarity = "", status = "", sortBy = "nlp_analyzed_at", sortOrder = "desc" } = {}
) {
  const params = { limit, sort_by: sortBy, sort_order: sortOrder };
```

- [ ] **Step 2: Display richer summary fields without breaking current drawer usage**

```javascript
{ label: "关键词数", value: (summary.keyword_stats || []).length },
{ label: "代表评论", value: (summary.representative_reviews || []).length },
```

- [ ] **Step 3: Keep the drawer visual style aligned with the existing design language**

```css
.summary-card {
  border: 1px solid rgba(32, 201, 151, 0.2);
  background: rgba(248, 250, 252, 0.92);
  border-radius: 12px;
}
```

- [ ] **Step 4: Verify the frontend still builds and the drawer does not crash on new fields**

Run: `npm test -- --runInBand` or the repo's existing frontend test command
Expected: PASS for the current frontend tests, or no regression in the existing NLP view test coverage.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/nlp.js frontend/src/views/NlpView.vue frontend/src/components/nlp/NlpResultsDrawer.vue
git commit -m "feat: adapt nlp drawer to richer analysis payloads"
```

### Task 6: Run End-To-End Verification For Phase 3A

**Files:**
- Modify: `docs/superpowers/plans/2026-04-02-phase-3a-nlp-triclassification-and-reporting.md`

- [ ] **Step 1: Run focused backend NLP test suites**

Run: `pytest backend/tests/test_nlp_calibration.py backend/tests/test_nlp_analyzer.py backend/tests/test_nlp_worker.py backend/tests/test_nlp_api.py backend/tests/test_mock_api.py -v`
Expected: PASS across calibration, analyzers, workers, API contracts, and reports aggregation.

- [ ] **Step 2: Run any available frontend NLP view test coverage**

Run: `npm test -- --runInBand`
Expected: PASS, or record the exact blocker if the repo does not have a stable frontend test command.

- [ ] **Step 3: Perform manual verification**

Run:

```bash
curl http://localhost:8000/api/v1/nlp/movies/<movie_id>/results?limit=20
curl http://localhost:8000/api/v1/reports/movies/<movie_id>/sentiment
curl http://localhost:8000/api/v1/reports/movies/<movie_id>/wordcloud
```

Expected: review data contains `POSITIVE / NEUTRAL / NEGATIVE`, keyword arrays are non-empty for analyzed rows, and reports endpoints return real aggregate data.

- [ ] **Step 4: Update the plan file if execution uncovers scope or contract changes**

```markdown
- Note any deviations in the verification section so the delivery summary reflects reality.
```
