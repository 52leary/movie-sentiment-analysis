# Phase 03C Binary NLP And Drawer UX Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Standardize the NLP business flow around binary sentiment and rebuild the NLP results drawer so users can browse long review analyses with pagination, sorting, and score filtering instead of a wide horizontal table.

**Architecture:** Keep the current FastAPI + Celery + SQLAlchemy Async + Redis backend and Vue 3 + Element Plus frontend boundaries. Collapse the business contract to `POSITIVE` / `NEGATIVE`, define `nlp_score` as positive probability, extend the existing NLP results endpoint for pagination and filtering, and replace the drawer’s primary table view with vertically stacked review cards.

**Tech Stack:** Python, FastAPI, SQLAlchemy Async, Celery, Redis, Vue 3, Element Plus, Vitest, pytest

---

## File Structure

- Modify: `backend/app/workers/nlp/calibration.py`
  Purpose: remove business-level neutral generation and keep binary score semantics stable.
- Modify: `backend/app/workers/nlp/tasks.py`
  Purpose: persist binary polarity and positive-probability score consistently from the analyzer pipeline.
- Modify: `backend/app/services/nlp_results_service.py`
  Purpose: remove neutral summary logic, add pagination, and support score-based sorting/filtering.
- Modify: `backend/app/api/routes/nlp.py`
  Purpose: expose `page` and `page_size` query parameters alongside existing filters.
- Modify: `backend/app/schemas/nlp.py`
  Purpose: keep query schema aligned with paging and sorting inputs.
- Modify: `backend/tests/test_nlp_calibration.py`
  Purpose: lock binary calibration expectations and prevent neutral regressions.
- Modify: `backend/tests/test_nlp_worker.py`
  Purpose: verify the worker persists binary polarity and score semantics.
- Modify: `backend/tests/test_nlp_api.py`
  Purpose: verify endpoint filters, pagination, summary counts, and response shape.
- Modify: `frontend/src/api/nlp.js`
  Purpose: pass through paging, score filters, and sorting options to the backend.
- Modify: `frontend/src/views/NlpView.vue`
  Purpose: store paging and sorting state for the drawer and reload results predictably.
- Modify: `frontend/src/components/nlp/NlpResultsDrawer.vue`
  Purpose: replace the wide table with a summary + toolbar + vertical result-card layout.
- Modify: `frontend/src/tests/nlp-api.spec.js`
  Purpose: verify the frontend helper builds correct query params.
- Modify: `frontend/src/tests/nlp-view.spec.js`
  Purpose: verify result loading, filter changes, and pagination/sorting interactions.

### Task 1: Collapse The NLP Business Contract To Binary

**Files:**
- Modify: `backend/app/workers/nlp/calibration.py`
- Modify: `backend/app/workers/nlp/tasks.py`
- Test: `backend/tests/test_nlp_calibration.py`
- Test: `backend/tests/test_nlp_worker.py`

- [ ] **Step 1: Write failing backend tests for binary-only polarity**

```python
def test_negative_patterns_push_result_to_negative_without_neutral():
    result = calibrate_sentiment(
        text="真的不喜欢，不好看，没感觉",
        rating_stars=2,
        raw_label="NEGATIVE",
        raw_probs={"POSITIVE": 0.18, "NEGATIVE": 0.82},
        low_confidence_threshold=0.6,
    )

    assert result.final_label == "NEGATIVE"
    assert result.final_score < 0.5
    assert set(result.adjusted_probs.keys()) == {"POSITIVE", "NEGATIVE"}


def test_process_movie_reviews_persists_binary_score(monkeypatch):
    assert processed.nlp_status == "DONE"
    assert processed.nlp_polarity in {"POSITIVE", "NEGATIVE"}
    assert 0.0 <= processed.nlp_score <= 1.0
    assert processed.nlp_model_version
```

- [ ] **Step 2: Run the focused backend tests to verify they fail**

Run: `pytest backend/tests/test_nlp_calibration.py backend/tests/test_nlp_worker.py -v`
Expected: FAIL because the current calibration and worker path still assume `NEUTRAL` can appear in the business result and worker fixtures still persist triclass payloads.

- [ ] **Step 3: Implement binary score semantics and light calibration**

```python
POLARITY_LABELS: tuple[str, ...] = ("POSITIVE", "NEGATIVE")


def _normalize_probs(probs: dict[str, float]) -> dict[str, float]:
    positive = max(0.0, float(probs.get("POSITIVE", 0.0)))
    negative = max(0.0, float(probs.get("NEGATIVE", 0.0)))
    total = positive + negative
    if total <= 0:
        return {"POSITIVE": 0.5, "NEGATIVE": 0.5}
    return {"POSITIVE": positive / total, "NEGATIVE": negative / total}


def calibrate_sentiment(...):
    adjusted = _normalize_probs(raw_probs)
    rule_hits: list[str] = []

    if rating_stars in {4, 5}:
        _apply_delta(adjusted, "POSITIVE", 0.05)
        _apply_delta(adjusted, "NEGATIVE", -0.03)
        rule_hits.append("rating:high")
    elif rating_stars in {1, 2}:
        _apply_delta(adjusted, "NEGATIVE", 0.05)
        _apply_delta(adjusted, "POSITIVE", -0.03)
        rule_hits.append("rating:low")

    adjusted = _normalize_probs(adjusted)
    final_label = "POSITIVE" if adjusted["POSITIVE"] >= adjusted["NEGATIVE"] else "NEGATIVE"
    final_score = round(adjusted["POSITIVE"], 4)
    return CalibrationResult(
        final_label=final_label,
        final_score=final_score,
        confidence=round(adjusted[final_label], 4),
        rule_hits=rule_hits,
        adjusted_probs={label: round(score, 4) for label, score in adjusted.items()},
    )
```

```python
review.nlp_polarity = calibration.final_label
review.nlp_score = calibration.final_score
review.nlp_confidence = calibration.confidence
review.nlp_model_version = getattr(analyzer, "model_version", f"binary:{settings.nlp_analyzer_backend}")
```

- [ ] **Step 4: Run the focused backend tests to verify they pass**

Run: `pytest backend/tests/test_nlp_calibration.py backend/tests/test_nlp_worker.py -v`
Expected: PASS with no business-level `NEUTRAL` assertions remaining and binary score semantics verified.

- [ ] **Step 5: Commit**

```bash
git add backend/app/workers/nlp/calibration.py backend/app/workers/nlp/tasks.py backend/tests/test_nlp_calibration.py backend/tests/test_nlp_worker.py
git commit -m "feat: standardize nlp business flow to binary sentiment"
```

### Task 2: Extend The Results Endpoint With Pagination And Binary Summary

**Files:**
- Modify: `backend/app/services/nlp_results_service.py`
- Modify: `backend/app/api/routes/nlp.py`
- Modify: `backend/app/schemas/nlp.py`
- Test: `backend/tests/test_nlp_api.py`

- [ ] **Step 1: Write failing API tests for paging, binary summary, and score filters**

```python
response = client.get(
    f"/api/v1/nlp/movies/{movie_id}/results?page=2&page_size=2&status=DONE&sort_by=nlp_score&sort_order=asc&score_min=0.0&score_max=0.3"
)
body = response.json()

assert body["data"]["filters"] == {
    "page": 2,
    "page_size": 2,
    "polarity": None,
    "status": "DONE",
    "sort_by": "nlp_score",
    "sort_order": "asc",
    "score_min": 0.0,
    "score_max": 0.3,
}
assert body["data"]["summary"]["positive_reviews"] == 1
assert body["data"]["summary"]["negative_reviews"] == 2
assert "neutral_reviews" not in body["data"]["summary"]
assert body["data"]["pagination"] == {
    "page": 2,
    "page_size": 2,
    "total": 5,
    "total_pages": 3,
}
```

- [ ] **Step 2: Run the API tests to verify they fail**

Run: `pytest backend/tests/test_nlp_api.py -v`
Expected: FAIL because the endpoint still exposes `limit`, returns neutral summary fields, and does not provide a pagination envelope.

- [ ] **Step 3: Implement paged querying and binary summary shaping**

```python
@router.get("/movies/{movie_id}/results")
async def movie_results(
    movie_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    polarity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    sort_by: str = Query(default="nlp_score"),
    sort_order: str = Query(default="desc"),
    score_min: float | None = Query(default=None, ge=0.0, le=1.0),
    score_max: float | None = Query(default=None, ge=0.0, le=1.0),
    session: AsyncSession = Depends(get_db),
):
    data = await nlp_results_service.get_movie_results(
        session,
        movie_id,
        page=page,
        page_size=page_size,
        polarity=polarity,
        status=status,
        sort_by=sort_by,
        sort_order=sort_order,
        score_min=score_min,
        score_max=score_max,
    )
    return {"code": 200, "message": "success", "data": data}
```

```python
offset = (page - 1) * page_size
total = await session.scalar(select(func.count()).select_from(filtered_query.subquery()))
reviews = list(await session.scalars(filtered_query.offset(offset).limit(page_size)))

return {
    "movie": {"movie_id": movie.id, "title": movie.title},
    "filters": {...},
    "summary": {
        "total_reviews": _to_int(summary_row.total_reviews),
        "done_reviews": _to_int(summary_row.done_reviews),
        "processing_reviews": _to_int(summary_row.processing_reviews),
        "pending_reviews": _to_int(summary_row.pending_reviews),
        "failed_reviews": _to_int(summary_row.failed_reviews),
        "positive_reviews": _to_int(summary_row.positive_reviews),
        "negative_reviews": _to_int(summary_row.negative_reviews),
        "average_score": ...,
        "current_job_status": latest_task.status if latest_task else "IDLE",
        "keyword_stats": keyword_stats,
        "wordcloud": wordcloud,
    },
    "reviews": [...],
    "pagination": {
        "page": page,
        "page_size": page_size,
        "total": _to_int(total),
        "total_pages": max(1, math.ceil(_to_int(total) / page_size)),
    },
}
```

- [ ] **Step 4: Run the API tests to verify they pass**

Run: `pytest backend/tests/test_nlp_api.py -v`
Expected: PASS with binary summary fields, score filters, and pagination metadata all present.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/nlp_results_service.py backend/app/api/routes/nlp.py backend/app/schemas/nlp.py backend/tests/test_nlp_api.py
git commit -m "feat: add paged binary nlp result queries"
```

### Task 3: Update The Frontend NLP API Helper And View State

**Files:**
- Modify: `frontend/src/api/nlp.js`
- Modify: `frontend/src/views/NlpView.vue`
- Test: `frontend/src/tests/nlp-api.spec.js`
- Test: `frontend/src/tests/nlp-view.spec.js`

- [ ] **Step 1: Write failing frontend tests for paging and binary filters**

```javascript
await fetchNlpMovieResults(6, {
  page: 2,
  pageSize: 10,
  polarity: "NEGATIVE",
  status: "DONE",
  sortBy: "nlp_score",
  sortOrder: "asc",
  scoreMin: 0.0,
  scoreMax: 0.3
})

expect(apiClient.get).toHaveBeenCalledWith("/nlp/movies/6/results", {
  params: {
    page: 2,
    page_size: 10,
    polarity: "NEGATIVE",
    status: "DONE",
    sort_by: "nlp_score",
    sort_order: "asc",
    score_min: 0.0,
    score_max: 0.3
  }
})
```

```javascript
expect(fetchNlpMovieResults).toHaveBeenCalledWith(1, {
  page: 1,
  pageSize: 10,
  polarity: "",
  status: "",
  sortBy: "nlp_score",
  sortOrder: "desc",
  scoreMin: null,
  scoreMax: null
})
```

- [ ] **Step 2: Run the frontend tests to verify they fail**

Run: `cd frontend && npx vitest run src/tests/nlp-api.spec.js src/tests/nlp-view.spec.js`
Expected: FAIL because the helper still sends `limit` and the view still stores the old drawer filter state.

- [ ] **Step 3: Implement paged result loading in the frontend**

```javascript
export async function fetchNlpMovieResults(
  movieId,
  {
    page = 1,
    pageSize = 10,
    polarity = "",
    status = "",
    sortBy = "nlp_score",
    sortOrder = "desc",
    scoreMin = null,
    scoreMax = null
  } = {}
) {
  const params = {
    page,
    page_size: pageSize,
    sort_by: sortBy,
    sort_order: sortOrder
  }
  if (polarity) params.polarity = polarity
  if (status) params.status = status
  if (scoreMin !== null && scoreMin !== undefined) params.score_min = scoreMin
  if (scoreMax !== null && scoreMax !== undefined) params.score_max = scoreMax

  const response = await apiClient.get(`/nlp/movies/${movieId}/results`, { params })
  return response.data.data
}
```

```javascript
const resultsFilters = reactive({
  page: 1,
  pageSize: 10,
  polarity: "",
  status: "",
  sortBy: "nlp_score",
  sortOrder: "desc",
  scoreMin: null,
  scoreMax: null
})
```

- [ ] **Step 4: Run the frontend tests to verify they pass**

Run: `cd frontend && npx vitest run src/tests/nlp-api.spec.js src/tests/nlp-view.spec.js`
Expected: PASS with helper params and view state updated to the new query contract.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/nlp.js frontend/src/views/NlpView.vue frontend/src/tests/nlp-api.spec.js frontend/src/tests/nlp-view.spec.js
git commit -m "feat: wire paged binary nlp result queries into the view"
```

### Task 4: Rebuild The Results Drawer Around Vertical Review Cards

**Files:**
- Modify: `frontend/src/components/nlp/NlpResultsDrawer.vue`
- Modify: `frontend/src/views/NlpView.vue`
- Test: `frontend/src/tests/nlp-view.spec.js`

- [ ] **Step 1: Write failing view-level assertions for the new drawer interactions**

```javascript
await wrapper.vm.handleResultsFilterChange({
  polarity: "NEGATIVE",
  status: "DONE",
  sortBy: "nlp_score",
  sortOrder: "asc",
  scoreMin: 0.0,
  scoreMax: 0.3,
  page: 1
})

expect(fetchNlpMovieResults).toHaveBeenLastCalledWith(1, {
  page: 1,
  pageSize: 10,
  polarity: "NEGATIVE",
  status: "DONE",
  sortBy: "nlp_score",
  sortOrder: "asc",
  scoreMin: 0.0,
  scoreMax: 0.3
})
```

- [ ] **Step 2: Run the frontend tests to verify they fail**

Run: `cd frontend && npx vitest run src/tests/nlp-view.spec.js`
Expected: FAIL because the drawer does not yet emit the richer filter payload or handle page changes.

- [ ] **Step 3: Replace the wide table with cards, toolbar, and pagination**

```vue
<section v-else-if="result" class="drawer-shell">
  <div class="summary-grid">
    <article v-for="metric in metrics" :key="metric.label" class="summary-card">
      <p>{{ metric.label }}</p>
      <strong>{{ metric.value }}</strong>
    </article>
  </div>

  <div class="filters-row">
    <el-select :model-value="filters.polarity" @change="handlePolarityChange">
      <el-option label="全部情感" value="" />
      <el-option label="正向" value="POSITIVE" />
      <el-option label="负向" value="NEGATIVE" />
    </el-select>
    <el-select :model-value="filters.scoreBand" @change="handleScoreBandChange">
      <el-option label="全部评分" value="all" />
      <el-option label="高分积极" value="high_positive" />
      <el-option label="边界摇摆" value="borderline" />
      <el-option label="低分消极" value="high_negative" />
    </el-select>
    <el-select :model-value="filters.sortBy" @change="handleSortByChange">
      <el-option label="按分析评分" value="nlp_score" />
      <el-option label="按星级" value="rating_stars" />
      <el-option label="按分析时间" value="nlp_analyzed_at" />
    </el-select>
  </div>

  <section class="review-card-list">
    <article v-for="review in result.reviews" :key="review.id" class="review-card">
      <header class="review-card__meta">
        <strong>{{ review.author || "匿名用户" }}</strong>
        <span>{{ review.rating_stars ?? "-" }} 星</span>
        <el-tag :type="review.nlp_polarity === 'POSITIVE' ? 'success' : 'danger'">
          {{ review.nlp_polarity === "POSITIVE" ? "正向" : "消极" }}
        </el-tag>
        <span>评分 {{ formatScore(review.nlp_score) }}</span>
        <span>置信度 {{ formatScore(review.nlp_confidence) }}</span>
      </header>
      <div class="review-card__keywords">
        <el-tag v-for="keyword in review.nlp_keywords" :key="keyword" effect="plain">{{ keyword }}</el-tag>
      </div>
      <p class="review-card__content">{{ review.content }}</p>
    </article>
  </section>

  <el-pagination
    layout="prev, pager, next, total"
    :current-page="pagination.page"
    :page-size="pagination.page_size"
    :total="pagination.total"
    @current-change="handlePageChange"
  />
</section>
```

- [ ] **Step 4: Run the frontend tests to verify they pass**

Run: `cd frontend && npx vitest run src/tests/nlp-view.spec.js`
Expected: PASS with the drawer interactions driven by the new filter payload and no dependence on a wide table for the primary reading path.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/nlp/NlpResultsDrawer.vue frontend/src/views/NlpView.vue frontend/src/tests/nlp-view.spec.js
git commit -m "feat: redesign nlp results drawer for vertical review browsing"
```

### Task 5: Final Verification For Phase 03C

**Files:**
- Modify: `docs/superpowers/plans/2026-04-02-phase-03c-binary-nlp-and-drawer-ux.md`

- [ ] **Step 1: Run the focused backend verification suite**

Run: `pytest backend/tests/test_nlp_calibration.py backend/tests/test_nlp_worker.py backend/tests/test_nlp_api.py -v`
Expected: PASS with binary polarity, paging, score filtering, and summary contract verified.

- [ ] **Step 2: Run the focused frontend verification suite**

Run: `cd frontend && npx vitest run src/tests/nlp-api.spec.js src/tests/nlp-view.spec.js`
Expected: PASS with updated request params, view state, and drawer interactions.

- [ ] **Step 3: Perform manual browser verification against the NLP page**

Run:

```bash
docker compose up -d
```

Then in the browser:

1. Open `/nlp`
2. Trigger or reuse a movie analysis result set
3. Open the result drawer
4. Verify no bottom horizontal browser scroll is needed to read a long review
5. Verify changing sort order updates the visible result order
6. Verify score-band filtering narrows the list
7. Verify pagination loads the next page without clearing filters

Expected:

- `NEUTRAL` does not appear anywhere in the drawer filter UI or summary
- `nlp_score desc` shows the most positive comments first
- `nlp_score asc` shows the most negative comments first
- long comment bodies wrap and remain readable inside the drawer

- [ ] **Step 4: Record any runtime gaps directly in this plan**

```markdown
- Note missing local services, stale worker containers, or sample-data shortages if manual verification cannot be completed exactly as planned.
```

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/plans/2026-04-02-phase-03c-binary-nlp-and-drawer-ux.md
git commit -m "docs: finalize binary nlp and drawer ux verification plan"
```

