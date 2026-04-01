# NLP Results Drawer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an in-page `/nlp` results drawer so users can inspect movie-level NLP summary metrics and review-level analysis details without leaving the scheduling screen, including while analysis is still running.

**Architecture:** Keep the existing `/nlp` progress polling flow intact and add a dedicated backend results endpoint for one movie. On the frontend, extend each movie progress card with a “查看结果” action that opens an `Element Plus` drawer. The drawer fetches a movie-scoped summary plus the latest review results and refreshes only while the selected movie is still processing.

**Tech Stack:** FastAPI, SQLAlchemy Async, MySQL/SQLite test DB, Vue 3, Element Plus `Drawer`/`Table`, Axios, Vitest, Pytest.

---

## File Structure And Responsibilities

- Backend:
  - Modify: `backend/app/api/routes/nlp.py`
  - Create: `backend/app/services/nlp_results_service.py`
  - Modify: `backend/tests/test_nlp_api.py`
- Frontend:
  - Modify: `frontend/src/api/nlp.js`
  - Modify: `frontend/src/components/nlp/NlpMovieProgressCard.vue`
  - Create: `frontend/src/components/nlp/NlpResultsDrawer.vue`
  - Modify: `frontend/src/views/NlpView.vue`
  - Modify: `frontend/src/tests/nlp-view.spec.js`
  - Modify: `frontend/src/tests/views.spec.js`

## Task 1: Add Movie NLP Results API

**Files:**
- Create: `backend/app/services/nlp_results_service.py`
- Modify: `backend/app/api/routes/nlp.py`
- Modify: `backend/tests/test_nlp_api.py`

- [ ] **Step 1: Write the failing backend tests for the movie results endpoint**

```python
# backend/tests/test_nlp_api.py
def test_movie_results_endpoint_returns_summary_and_reviews():
    async def _seed() -> int:
        async with AsyncSessionLocal() as session:
            movie = Movie(
                douban_id="4000010",
                title="结果抽屉电影",
                poster_url=None,
                rating=8.8,
                review_count=4,
                spider_status="idle",
            )
            session.add(movie)
            await session.flush()
            session.add_all(
                [
                    Review(
                        movie_id=movie.id,
                        author="A",
                        content="正向评论",
                        rating_stars=5,
                        nlp_status="DONE",
                        nlp_polarity="POSITIVE",
                        nlp_score=0.91,
                        nlp_keywords='["演技","配乐"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 10, 0, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="B",
                        content="中性评论",
                        rating_stars=3,
                        nlp_status="DONE",
                        nlp_polarity="NEUTRAL",
                        nlp_score=0.54,
                        nlp_keywords='["节奏"]',
                        nlp_analyzed_at=datetime(2026, 4, 1, 9, 59, 0),
                    ),
                    Review(
                        movie_id=movie.id,
                        author="C",
                        content="失败评论",
                        rating_stars=2,
                        nlp_status="FAILED",
                        nlp_error_message="bad text",
                    ),
                    Review(
                        movie_id=movie.id,
                        author="D",
                        content="处理中评论",
                        rating_stars=4,
                        nlp_status="PROCESSING",
                    ),
                ]
            )
            session.add(
                Task(
                    task_uuid="result-job-1",
                    movie_id=movie.id,
                    task_type="NLP_ANALYSIS",
                    status="STARTED",
                    queued_reviews=4,
                    processed_reviews=2,
                    failed_reviews=1,
                    message="processing",
                )
            )
            await session.commit()
            return movie.id

    movie_id = asyncio.run(_seed())

    response = client.get(f"/api/v1/nlp/movies/{movie_id}/results?limit=10")
    body = response.json()

    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["movie"]["movie_id"] == movie_id
    assert body["data"]["summary"]["positive_reviews"] == 1
    assert body["data"]["summary"]["neutral_reviews"] == 1
    assert body["data"]["summary"]["negative_reviews"] == 0
    assert body["data"]["summary"]["failed_reviews"] == 1
    assert body["data"]["summary"]["processing_reviews"] == 1
    assert body["data"]["summary"]["current_job_status"] == "STARTED"
    assert body["data"]["summary"]["average_score"] == 0.73
    assert body["data"]["reviews"][0]["author"] == "A"
    assert body["data"]["reviews"][0]["nlp_keywords"] == ["演技", "配乐"]
    assert body["data"]["reviews"][2]["nlp_error_message"] == "bad text"


def test_movie_results_endpoint_returns_404_when_movie_missing():
    response = client.get("/api/v1/nlp/movies/999999/results")
    body = response.json()

    assert response.status_code == 404
    assert body["code"] == 404
    assert body["message"] == "movie not found"
    assert body["data"] is None
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && python -m pytest tests/test_nlp_api.py -v`

Expected: FAIL because `/api/v1/nlp/movies/{movie_id}/results` does not exist yet.

- [ ] **Step 3: Implement the results aggregation service**

```python
# backend/app/services/nlp_results_service.py
import json

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.movie import Movie
from app.models.review import Review
from app.models.task import Task
from app.services.nlp_service import NLPServiceError


class NLPResultsService:
    async def get_movie_results(self, session: AsyncSession, movie_id: int, limit: int = 50) -> dict:
        movie = await session.get(Movie, movie_id)
        if movie is None:
            raise NLPServiceError(404, "movie not found")

        summary_row = await session.execute(
            select(
                func.count(Review.id).label("total_reviews"),
                func.sum(case((Review.nlp_status == "DONE", 1), else_=0)).label("done_reviews"),
                func.sum(case((Review.nlp_status == "PROCESSING", 1), else_=0)).label("processing_reviews"),
                func.sum(case((Review.nlp_status == "FAILED", 1), else_=0)).label("failed_reviews"),
                func.sum(
                    case(
                        ((Review.nlp_status.is_(None)) | (Review.nlp_status == "PENDING"), 1),
                        else_=0,
                    )
                ).label("pending_reviews"),
                func.sum(case((Review.nlp_polarity == "POSITIVE", 1), else_=0)).label("positive_reviews"),
                func.sum(case((Review.nlp_polarity == "NEUTRAL", 1), else_=0)).label("neutral_reviews"),
                func.sum(case((Review.nlp_polarity == "NEGATIVE", 1), else_=0)).label("negative_reviews"),
                func.avg(Review.nlp_score).label("average_score"),
                func.max(Review.nlp_analyzed_at).label("last_analyzed_at"),
            ).where(Review.movie_id == movie_id)
        )
        row = summary_row.one()

        latest_job = await session.scalar(
            select(Task)
            .where(Task.movie_id == movie_id, Task.task_type == "NLP_ANALYSIS")
            .order_by(Task.created_at.desc(), Task.id.desc())
        )

        reviews = list(
            await session.scalars(
                select(Review)
                .where(Review.movie_id == movie_id)
                .order_by(Review.nlp_analyzed_at.desc().nullslast(), Review.id.desc())
                .limit(limit)
            )
        )

        return {
            "movie": {"movie_id": movie.id, "title": movie.title},
            "summary": {
                "total_reviews": int(row.total_reviews or 0),
                "done_reviews": int(row.done_reviews or 0),
                "processing_reviews": int(row.processing_reviews or 0),
                "pending_reviews": int(row.pending_reviews or 0),
                "failed_reviews": int(row.failed_reviews or 0),
                "positive_reviews": int(row.positive_reviews or 0),
                "neutral_reviews": int(row.neutral_reviews or 0),
                "negative_reviews": int(row.negative_reviews or 0),
                "average_score": round(float(row.average_score), 2) if row.average_score is not None else None,
                "last_analyzed_at": row.last_analyzed_at.isoformat() if row.last_analyzed_at else None,
                "current_job_status": latest_job.status if latest_job else "IDLE",
            },
            "reviews": [
                {
                    "id": item.id,
                    "author": item.author,
                    "rating_stars": item.rating_stars,
                    "content": item.content,
                    "nlp_status": item.nlp_status,
                    "nlp_polarity": item.nlp_polarity,
                    "nlp_score": item.nlp_score,
                    "nlp_keywords": json.loads(item.nlp_keywords) if item.nlp_keywords else [],
                    "nlp_analyzed_at": item.nlp_analyzed_at.isoformat() if item.nlp_analyzed_at else None,
                    "nlp_error_message": item.nlp_error_message,
                }
                for item in reviews
            ],
        }


nlp_results_service = NLPResultsService()
```

- [ ] **Step 4: Wire the route into the existing NLP router**

```python
# backend/app/api/routes/nlp.py
from fastapi import APIRouter, Depends, Query

from app.services.nlp_results_service import nlp_results_service


@router.get("/movies/{movie_id}/results")
async def movie_results(
    movie_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
):
    try:
        data = await nlp_results_service.get_movie_results(session, movie_id, limit=limit)
    except NLPServiceError as exc:
        return _error_response(exc.status_code, exc.message)
    return {"code": 200, "message": "success", "data": data}
```

- [ ] **Step 5: Run the backend results tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_nlp_api.py -v`

Expected: PASS, including the new results endpoint tests.

- [ ] **Step 6: Commit**

```bash
git add backend/app/services/nlp_results_service.py backend/app/api/routes/nlp.py backend/tests/test_nlp_api.py
git commit -m "feat: add nlp movie results api"
```

## Task 2: Add Drawer API Helpers And UI Building Blocks

**Files:**
- Modify: `frontend/src/api/nlp.js`
- Modify: `frontend/src/components/nlp/NlpMovieProgressCard.vue`
- Create: `frontend/src/components/nlp/NlpResultsDrawer.vue`
- Modify: `frontend/src/tests/nlp-view.spec.js`

- [ ] **Step 1: Write the failing frontend test for loading movie results**

```javascript
// frontend/src/tests/nlp-view.spec.js
vi.mock("@/api/nlp", () => ({
  fetchNlpMovieProgress: vi.fn(),
  startMovieAnalysis: vi.fn(),
  fetchNlpMovieResults: vi.fn()
}));

import { fetchNlpMovieProgress, fetchNlpMovieResults, startMovieAnalysis } from "@/api/nlp";

const stubs = {
  "el-button": { template: "<button @click=\"$emit('click')\"><slot /></button>" },
  "el-progress": { template: "<div><slot /></div>" },
  "el-tag": { template: "<span><slot /></span>" },
  "el-drawer": { template: "<div><slot /></div>" },
  "el-table": { template: "<div><slot /></div>" },
  "el-table-column": { template: "<div><slot /></div>" },
  NlpMovieProgressCard: {
    props: ["item", "busyMovieId"],
    template:
      "<button class='view-btn' @click=\"$emit('view-results', item.movie_id)\">{{ item.title }}</button>"
  }
};

it("opens the results drawer and loads movie results", async () => {
  fetchNlpMovieProgress.mockResolvedValue({
    summary: { pending_reviews: 0, done_reviews: 20, worker_status: "idle" },
    items: [
      {
        movie_id: 1,
        title: "测试电影",
        total_reviews: 10,
        done_reviews: 10,
        processing_reviews: 0,
        failed_reviews: 0,
        progress_percent: 100,
        current_job_status: "SUCCESS"
      }
    ]
  });
  fetchNlpMovieResults.mockResolvedValueOnce({
    movie: { movie_id: 1, title: "测试电影" },
    summary: { total_reviews: 10, done_reviews: 10, positive_reviews: 6 },
    reviews: [{ id: 9, author: "A", content: "评论", nlp_polarity: "POSITIVE" }]
  });

  const wrapper = shallowMount(NlpView, { global: { stubs } });
  await flushPromises();
  await wrapper.find(".view-btn").trigger("click");
  await flushPromises();

  expect(fetchNlpMovieResults).toHaveBeenCalledWith(1, { limit: 50 });
  expect(wrapper.text()).toContain("测试电影");
});
```

- [ ] **Step 2: Run the frontend test to verify it fails**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-view.spec.js`

Expected: FAIL because the view does not support loading results yet.

- [ ] **Step 3: Add the frontend API helper for movie results**

```javascript
// frontend/src/api/nlp.js
export async function fetchNlpMovieResults(movieId, { limit = 50 } = {}) {
  const response = await apiClient.get(`/nlp/movies/${movieId}/results`, {
    params: { limit }
  });
  return response.data.data;
}
```

- [ ] **Step 4: Extend the movie progress card with a result action**

```vue
<!-- frontend/src/components/nlp/NlpMovieProgressCard.vue -->
<template>
  <article class="movie-progress-card">
    <div class="meta">
      <div class="title-row">
        <h3>{{ item.title }}</h3>
        <el-tag effect="plain" :type="tagType">{{ item.current_job_status }}</el-tag>
      </div>
      <p>总评论 {{ item.total_reviews }} · 已分析 {{ item.done_reviews }} · 待分析 {{ item.pending_reviews }}</p>
      <p>处理中 {{ item.processing_reviews }} · 失败 {{ item.failed_reviews }}</p>
      <p v-if="item.last_analyzed_at" class="time">最近完成 {{ item.last_analyzed_at }}</p>
    </div>
    <div class="actions">
      <el-progress :percentage="item.progress_percent" color="#20C997" :stroke-width="12" />
      <div class="button-row">
        <el-button
          type="primary"
          :loading="busyMovieId === item.movie_id"
          @click="$emit('start', item.movie_id)"
        >
          启动分析
        </el-button>
        <el-button
          plain
          :disabled="!canViewResults"
          @click="$emit('view-results', item.movie_id)"
        >
          查看结果
        </el-button>
      </div>
    </div>
  </article>
</template>

<script setup>
const canViewResults = computed(() => {
  return (
    Number(props.item.done_reviews || 0) > 0 ||
    Number(props.item.processing_reviews || 0) > 0 ||
    Number(props.item.failed_reviews || 0) > 0
  );
});

defineEmits(["start", "view-results"]);
</script>
```

- [ ] **Step 5: Create the dedicated results drawer component**

```vue
<!-- frontend/src/components/nlp/NlpResultsDrawer.vue -->
<template>
  <el-drawer :model-value="modelValue" size="60%" @close="$emit('update:modelValue', false)">
    <template #header>
      <div class="drawer-header">
        <div>
          <h2>{{ result?.movie?.title || "分析结果" }}</h2>
          <p v-if="isRunning" class="subtitle">分析进行中，结果持续刷新中</p>
        </div>
        <el-tag :type="statusTagType">{{ result?.summary?.current_job_status || "IDLE" }}</el-tag>
      </div>
    </template>

    <section v-if="loading" class="drawer-state">加载中...</section>
    <section v-else-if="error" class="drawer-state">{{ error }}</section>
    <section v-else-if="result" class="drawer-shell">
      <div class="summary-grid">
        <article v-for="metric in metrics" :key="metric.label" class="summary-card">
          <p>{{ metric.label }}</p>
          <strong>{{ metric.value }}</strong>
        </article>
      </div>

      <el-table :data="result.reviews" stripe>
        <el-table-column prop="author" label="作者" width="120" />
        <el-table-column prop="rating_stars" label="星级" width="80" />
        <el-table-column prop="nlp_polarity" label="情感标签" width="110" />
        <el-table-column prop="nlp_score" label="分数" width="90" />
        <el-table-column label="关键词" min-width="180">
          <template #default="{ row }">{{ (row.nlp_keywords || []).join(" / ") || "-" }}</template>
        </el-table-column>
        <el-table-column prop="content" label="评论内容" min-width="280" show-overflow-tooltip />
        <el-table-column prop="nlp_analyzed_at" label="分析时间" width="180" />
        <el-table-column prop="nlp_error_message" label="错误信息" min-width="180" />
      </el-table>
    </section>
  </el-drawer>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  result: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  error: { type: String, default: "" }
});

defineEmits(["update:modelValue"]);

const isRunning = computed(() => props.result?.summary?.current_job_status === "STARTED");
const statusTagType = computed(() => {
  if (props.result?.summary?.current_job_status === "SUCCESS") return "success";
  if (props.result?.summary?.current_job_status === "STARTED") return "warning";
  if (props.result?.summary?.current_job_status === "FAILURE") return "danger";
  return "info";
});

const metrics = computed(() => {
  const summary = props.result?.summary || {};
  return [
    { label: "总评论", value: summary.total_reviews ?? 0 },
    { label: "已分析", value: summary.done_reviews ?? 0 },
    { label: "处理中", value: summary.processing_reviews ?? 0 },
    { label: "待分析", value: summary.pending_reviews ?? 0 },
    { label: "失败", value: summary.failed_reviews ?? 0 },
    { label: "正向", value: summary.positive_reviews ?? 0 },
    { label: "中性", value: summary.neutral_reviews ?? 0 },
    { label: "负向", value: summary.negative_reviews ?? 0 },
    { label: "平均分", value: summary.average_score ?? "-" },
    { label: "最近分析", value: summary.last_analyzed_at ?? "-" }
  ];
});
</script>
```

- [ ] **Step 6: Re-run the targeted frontend test**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-view.spec.js`

Expected: PASS for the new drawer-loading interaction.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/api/nlp.js frontend/src/components/nlp/NlpMovieProgressCard.vue frontend/src/components/nlp/NlpResultsDrawer.vue frontend/src/tests/nlp-view.spec.js
git commit -m "feat: add nlp results drawer ui building blocks"
```

## Task 3: Wire Drawer State Into The `/nlp` Page And Verify End-To-End UI

**Files:**
- Modify: `frontend/src/views/NlpView.vue`
- Modify: `frontend/src/tests/nlp-view.spec.js`
- Modify: `frontend/src/tests/views.spec.js`

- [ ] **Step 1: Write the failing frontend tests for live drawer refresh**

```javascript
// frontend/src/tests/nlp-view.spec.js
it("refreshes results while selected movie is still running", async () => {
  fetchNlpMovieProgress.mockResolvedValue({
    summary: { pending_reviews: 5, done_reviews: 20, worker_status: "busy" },
    items: [
      {
        movie_id: 1,
        title: "测试电影",
        total_reviews: 10,
        done_reviews: 4,
        processing_reviews: 2,
        failed_reviews: 0,
        progress_percent: 40,
        current_job_status: "STARTED"
      }
    ]
  });
  fetchNlpMovieResults
    .mockResolvedValueOnce({
      movie: { movie_id: 1, title: "测试电影" },
      summary: { current_job_status: "STARTED", done_reviews: 4 },
      reviews: []
    })
    .mockResolvedValueOnce({
      movie: { movie_id: 1, title: "测试电影" },
      summary: { current_job_status: "STARTED", done_reviews: 6 },
      reviews: []
    });

  const wrapper = shallowMount(NlpView, { global: { stubs } });
  await flushPromises();
  await wrapper.find(".view-btn").trigger("click");
  await flushPromises();

  await vi.advanceTimersByTimeAsync(5000);
  await flushPromises();

  expect(fetchNlpMovieResults).toHaveBeenCalledTimes(2);
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-view.spec.js`

Expected: FAIL because the page does not yet manage selected result state or drawer refresh.

- [ ] **Step 3: Implement drawer state management in the `/nlp` view**

```vue
<!-- frontend/src/views/NlpView.vue -->
<script setup>
import { ElMessage } from "element-plus";
import { onBeforeUnmount, onMounted, reactive, ref } from "vue";

import { fetchNlpMovieProgress, fetchNlpMovieResults, startMovieAnalysis } from "@/api/nlp";
import NlpMovieProgressCard from "@/components/nlp/NlpMovieProgressCard.vue";
import NlpResultsDrawer from "@/components/nlp/NlpResultsDrawer.vue";

const resultDrawerVisible = ref(false);
const selectedMovieId = ref(null);
const resultLoading = ref(false);
const resultError = ref("");
const selectedResult = ref(null);

async function loadResults(movieId) {
  resultLoading.value = true;
  resultError.value = "";
  try {
    selectedResult.value = await fetchNlpMovieResults(movieId, { limit: 50 });
  } catch {
    resultError.value = "拉取电影分析结果失败";
  } finally {
    resultLoading.value = false;
  }
}

async function handleViewResults(movieId) {
  selectedMovieId.value = movieId;
  resultDrawerVisible.value = true;
  await loadResults(movieId);
}

async function loadProgress() {
  try {
    const data = await fetchNlpMovieProgress();
    items.value = data.items || [];
    summary.pendingReviews = data.summary?.pending_reviews || 0;
    summary.doneReviews = data.summary?.done_reviews || 0;
    summary.workerStatus = data.summary?.worker_status || "idle";

    if (resultDrawerVisible.value && selectedMovieId.value) {
      const currentMovie = items.value.find((item) => item.movie_id === selectedMovieId.value);
      if (currentMovie?.current_job_status === "STARTED") {
        await loadResults(selectedMovieId.value);
      }
    }
  } catch {
    ElMessage.error("拉取 NLP 进度失败");
  }
}
</script>

<template>
  <section>
    <!-- existing shell -->
    <section v-if="items.length" class="movie-list">
      <NlpMovieProgressCard
        v-for="item in items"
        :key="item.movie_id"
        :item="item"
        :busy-movie-id="busyMovieId"
        @start="handleStart"
        @view-results="handleViewResults"
      />
    </section>

    <NlpResultsDrawer
      v-model="resultDrawerVisible"
      :result="selectedResult"
      :loading="resultLoading"
      :error="resultError"
    />
  </section>
</template>
```

- [ ] **Step 4: Update the view smoke test to include the drawer component**

```javascript
// frontend/src/tests/views.spec.js
const elementStubs = {
  "el-form": { template: "<form><slot /></form>" },
  "el-form-item": { template: "<div><slot /></div>" },
  "el-input": { template: "<input />" },
  "el-button": { template: "<button><slot /></button>" },
  "el-dialog": { template: "<div><slot /></div>" },
  "el-drawer": { template: "<div><slot /></div>" },
  "el-slider": { template: "<div />" },
  "el-tag": { template: "<span><slot /></span>" },
  "el-icon": { template: "<i><slot /></i>" },
  "el-progress": { template: "<div />" },
  "el-table": { template: "<div><slot /></div>" },
  "el-table-column": { template: "<div><slot /></div>" },
  NlpMovieProgressCard: { template: "<div>NLP Card</div>" },
  NlpResultsDrawer: { template: "<div>NLP Drawer</div>" }
};
```

- [ ] **Step 5: Run the frontend result drawer suite**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-view.spec.js src/tests/views.spec.js`

Expected: PASS.

- [ ] **Step 6: Run the broader frontend checks**

Run: `cd frontend && npm run test:unit -- src/tests/nlp-api.spec.js src/tests/nlp-view.spec.js src/tests/views.spec.js`

Expected: PASS

Run: `cd frontend && npm run build`

Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add frontend/src/views/NlpView.vue frontend/src/tests/nlp-view.spec.js frontend/src/tests/views.spec.js
git commit -m "feat: show movie nlp results in drawer"
```

## Task 4: Verify The Backend/Frontend Contract Against Real NLP Data

**Files:**
- No new files; verification only

- [ ] **Step 1: Re-run the backend API suite**

Run: `cd backend && python -m pytest tests/test_nlp_api.py -v`

Expected: PASS.

- [ ] **Step 2: Start or reuse the compose stack**

Run: `docker compose up -d --build mysql redis backend frontend celery-worker`

Expected: services are healthy/running.

- [ ] **Step 3: Check that `/nlp` progress still works**

Run:

```powershell
Invoke-RestMethod -Method Get -Uri 'http://localhost:8000/api/v1/nlp/movies/progress' | ConvertTo-Json -Depth 8
```

Expected: existing movie list still returns `{ code, message, data }`.

- [ ] **Step 4: Check that the new results endpoint works for an already analyzed movie**

Run:

```powershell
Invoke-RestMethod -Method Get -Uri 'http://localhost:8000/api/v1/nlp/movies/6/results?limit=20' | ConvertTo-Json -Depth 8
```

Expected:

- `code == 200`
- `summary.done_reviews > 0`
- `reviews` contains rows with `nlp_polarity`, `nlp_score`, and `nlp_keywords`

- [ ] **Step 5: Optional live validation while a movie is running**

Run:

```powershell
$body = '{"batch_size":50,"reprocess_failed":false}'
Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/v1/nlp/movies/5/analyze' -ContentType 'application/json' -Body $body
```

Then:

```powershell
Invoke-RestMethod -Method Get -Uri 'http://localhost:8000/api/v1/nlp/movies/5/results?limit=20' | ConvertTo-Json -Depth 8
```

Expected: `summary.current_job_status == "STARTED"` while the task is running and the `reviews` array shows completed/processing rows without waiting for the whole movie to finish.

- [ ] **Step 6: Check worker logs for task completion**

Run: `docker compose logs --tail=120 celery-worker`

Expected: worker completes the task normally; existing `nlp_bias_corrected ...` logs remain visible when matching reviews are processed.

