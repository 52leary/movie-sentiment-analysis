<template>
  <section>
    <h1 class="page-title">NLP 调度中心</h1>
    <article class="panel nlp-shell">
      <div class="row">
        <article class="stat-item">
          <p>待分析文本</p>
          <strong>{{ summary.pendingReviews }}</strong>
        </article>
        <article class="stat-item">
          <p>已分析文本</p>
          <strong>{{ summary.doneReviews }}</strong>
        </article>
        <article class="stat-item">
          <p>Worker 状态</p>
          <strong>{{ summary.workerStatus }}</strong>
        </article>
      </div>

      <section class="hint-bar">
        <p>面向电影级任务调度，启动后每 5 秒自动轮询进度。</p>
      </section>

      <section class="backend-bar">
        <p>请求后端 {{ backendStatus.requestedBackend }} · 生效后端 {{ backendStatus.activeBackend }} · 状态 {{ backendStatus.detail }}</p>
        <p v-if="backendStatus.modelVersion">模型版本 {{ backendStatus.modelVersion }}</p>
      </section>

      <NlpTaskProgressPanel
        v-if="currentTask"
        class="current-task-card"
        :task="currentTask"
        title="当前分析任务"
        :subtitle="currentTaskTitle"
        :cancelable="isNlpTaskActive(currentTask)"
        :cancel-loading="cancelLoading"
        @cancel="handleCancelCurrentTask"
      />

      <section v-if="items.length" class="movie-list">
        <NlpMovieProgressCard
          v-for="item in items"
          :key="item.movie_id"
          :item="item"
          :busy-movie-id="busyMovieId"
          @start="handleStart"
          @view-results="handleViewResults"
          @cancel="handleCancelTask"
        />
      </section>

      <section v-else class="empty-state">
        <p>当前还没有可展示的电影进度数据。</p>
      </section>
    </article>

    <NlpResultsDrawer
      v-model="resultDrawerVisible"
      :result="selectedResult"
      :loading="resultLoading"
      :error="resultError"
      :filters="resultsFilters"
      @filter-change="handleResultsFilterChange"
    />
  </section>
</template>

<script setup>
import { ElMessage } from "element-plus";
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";

import {
  cancelNlpJob,
  fetchNlpBackendStatus,
  fetchNlpMovieProgress,
  fetchNlpMovieResults,
  startMovieAnalysis
} from "@/api/nlp";
import NlpMovieProgressCard from "@/components/nlp/NlpMovieProgressCard.vue";
import NlpResultsDrawer from "@/components/nlp/NlpResultsDrawer.vue";
import NlpTaskProgressPanel from "@/components/nlp/NlpTaskProgressPanel.vue";
import { isNlpTaskActive, isNlpTaskTerminal, normalizeNlpTask } from "@/utils/nlpTask";

const items = ref([]);
const busyMovieId = ref(null);
const resultDrawerVisible = ref(false);
const selectedMovieId = ref(null);
const resultLoading = ref(false);
const resultError = ref("");
const selectedResult = ref(null);
const resultsFilters = reactive({
  page: 1,
  pageSize: 10,
  polarity: "",
  status: "",
  sortBy: "nlp_score",
  sortOrder: "desc",
  scoreMin: null,
  scoreMax: null
});
const summary = reactive({
  pendingReviews: 0,
  doneReviews: 0,
  workerStatus: "idle"
});
const backendStatus = reactive({
  requestedBackend: "-",
  activeBackend: "-",
  modelVersion: "",
  detail: "unknown"
});
const currentTask = ref(null);
const currentTaskMovieId = ref(null);
const cancelLoading = ref(false);

let pollTimer = null;

const currentTaskTitle = computed(() => {
  const movie = items.value.find((item) => item.movie_id === currentTaskMovieId.value);
  return movie?.title || currentTask.value?.statusText || "";
});

function resolveRequestErrorMessage(error, fallbackMessage) {
  return error?.response?.data?.message || error?.message || fallbackMessage;
}

onMounted(async () => {
  await loadBackendStatus();
  await loadProgress();
  pollTimer = window.setInterval(loadProgress, 5000);
});

onBeforeUnmount(() => {
  if (pollTimer) {
    window.clearInterval(pollTimer);
  }
});

async function loadProgress() {
  try {
    const data = await fetchNlpMovieProgress();
    items.value = data.items || [];
    summary.pendingReviews = data.summary?.pending_reviews || 0;
    summary.doneReviews = data.summary?.done_reviews || 0;
    summary.workerStatus = data.summary?.worker_status || "idle";
    syncCurrentTask(items.value);

    if (resultDrawerVisible.value && selectedMovieId.value) {
      const currentMovie = items.value.find((item) => item.movie_id === selectedMovieId.value);
      if (currentMovie?.current_job_status === "STARTED") {
        await loadResults(selectedMovieId.value, { silent: true });
      }
    }
  } catch {
    ElMessage.error("拉取 NLP 进度失败");
  }
}

async function loadBackendStatus() {
  try {
    const data = await fetchNlpBackendStatus();
    backendStatus.requestedBackend = data.requested_backend || "-";
    backendStatus.activeBackend = data.active_backend || "-";
    backendStatus.modelVersion = data.model_version || "";
    backendStatus.detail = data.detail || "unknown";
  } catch {
    backendStatus.requestedBackend = "-";
    backendStatus.activeBackend = "-";
    backendStatus.modelVersion = "";
    backendStatus.detail = "unavailable";
  }
}

function syncCurrentTask(movieItems) {
  if (currentTaskMovieId.value) {
    const matchedMovie = movieItems.find((item) => item.movie_id === currentTaskMovieId.value);
    const matchedTask = normalizeNlpTask(matchedMovie?.active_task);
    if (matchedTask) {
      currentTask.value = matchedTask;
      if (isNlpTaskTerminal(matchedTask)) {
        currentTaskMovieId.value = null;
      }
      return;
    }
  }

  const firstActive = movieItems
    .map((item) => ({
      movieId: item.movie_id,
      task: normalizeNlpTask(item.active_task)
    }))
    .find((entry) => isNlpTaskActive(entry.task));

  if (firstActive?.task) {
    currentTask.value = firstActive.task;
    currentTaskMovieId.value = firstActive.movieId;
    return;
  }

  currentTask.value = null;
  currentTaskMovieId.value = null;
}

async function loadResults(movieId, { silent = false } = {}) {
  if (!silent) {
    resultLoading.value = true;
  }
  resultError.value = "";
  try {
    selectedResult.value = await fetchNlpMovieResults(movieId, {
      page: resultsFilters.page,
      pageSize: resultsFilters.pageSize,
      polarity: resultsFilters.polarity,
      status: resultsFilters.status,
      sortBy: resultsFilters.sortBy,
      sortOrder: resultsFilters.sortOrder,
      scoreMin: resultsFilters.scoreMin,
      scoreMax: resultsFilters.scoreMax
    });
  } catch {
    resultError.value = "拉取电影分析结果失败";
  } finally {
    if (!silent) {
      resultLoading.value = false;
    }
  }
}

async function handleViewResults(movieId) {
  selectedMovieId.value = movieId;
  resultDrawerVisible.value = true;
  await loadResults(movieId);
}

async function handleResultsFilterChange(nextFilters) {
  resultsFilters.page = nextFilters.page ?? resultsFilters.page;
  resultsFilters.pageSize = nextFilters.pageSize ?? resultsFilters.pageSize;
  resultsFilters.polarity = nextFilters.polarity ?? "";
  resultsFilters.status = nextFilters.status ?? "";
  resultsFilters.sortBy = nextFilters.sortBy ?? resultsFilters.sortBy;
  resultsFilters.sortOrder = nextFilters.sortOrder ?? resultsFilters.sortOrder;
  resultsFilters.scoreMin = nextFilters.scoreMin ?? null;
  resultsFilters.scoreMax = nextFilters.scoreMax ?? null;
  if (selectedMovieId.value) {
    await loadResults(selectedMovieId.value);
  }
}

async function handleStart(movieId) {
  busyMovieId.value = movieId;
  try {
    const result = await startMovieAnalysis(movieId, {
      batchSize: 100,
      reprocessFailed: false
    });
    currentTask.value = normalizeNlpTask({
      ...result,
      movie_id: movieId,
      status_text: `等待分析 0/${result.queued_reviews || 0}`
    });
    currentTaskMovieId.value = movieId;
    ElMessage.success(`分析任务已启动：${result.job_id}`);
    await loadProgress();
  } catch (error) {
    ElMessage.error(resolveRequestErrorMessage(error, "启动分析失败"));
  } finally {
    busyMovieId.value = null;
  }
}

async function handleCancelTask(jobId) {
  if (!jobId) {
    return;
  }
  cancelLoading.value = true;
  try {
    await cancelNlpJob(jobId);
    ElMessage.success("分析任务已取消");
    await loadProgress();
  } catch (error) {
    ElMessage.error(resolveRequestErrorMessage(error, "取消分析失败"));
  } finally {
    cancelLoading.value = false;
  }
}

async function handleCancelCurrentTask() {
  await handleCancelTask(currentTask.value?.jobId);
}
</script>

<style scoped>
.nlp-shell {
  margin-top: 16px;
  padding: 20px;
  background:
    radial-gradient(circle at top left, rgba(32, 201, 151, 0.14), transparent 32%),
    linear-gradient(180deg, rgba(248, 250, 252, 0.96), rgba(255, 255, 255, 0.92));
}

.row {
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.stat-item {
  background: rgba(245, 247, 250, 0.96);
  border-radius: 16px;
  padding: 16px;
  border: 1px solid rgba(32, 201, 151, 0.14);
}

p {
  margin: 0;
  color: var(--text-secondary);
}

strong {
  display: block;
  margin-top: 8px;
  font-size: 30px;
}

.hint-bar {
  margin-top: 18px;
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(32, 201, 151, 0.08);
}

.backend-bar {
  margin-top: 14px;
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(68, 128, 247, 0.08);
}

.movie-list {
  margin-top: 18px;
  display: grid;
  gap: 14px;
}

.current-task-card {
  margin-top: 18px;
}

.empty-state {
  margin-top: 18px;
  border-radius: 16px;
  padding: 24px;
  text-align: center;
  background: rgba(245, 247, 250, 0.92);
}

@media (max-width: 900px) {
  .row {
    grid-template-columns: 1fr;
  }
}
</style>
