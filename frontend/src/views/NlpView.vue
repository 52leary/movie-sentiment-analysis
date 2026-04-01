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
import { onBeforeUnmount, onMounted, reactive, ref } from "vue";

import { fetchNlpMovieProgress, fetchNlpMovieResults, startMovieAnalysis } from "@/api/nlp";
import NlpMovieProgressCard from "@/components/nlp/NlpMovieProgressCard.vue";
import NlpResultsDrawer from "@/components/nlp/NlpResultsDrawer.vue";

const items = ref([]);
const busyMovieId = ref(null);
const resultDrawerVisible = ref(false);
const selectedMovieId = ref(null);
const resultLoading = ref(false);
const resultError = ref("");
const selectedResult = ref(null);
const resultsFilters = reactive({
  polarity: "",
  status: ""
});
const summary = reactive({
  pendingReviews: 0,
  doneReviews: 0,
  workerStatus: "idle"
});

let pollTimer = null;

onMounted(async () => {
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

async function loadResults(movieId, { silent = false } = {}) {
  if (!silent) {
    resultLoading.value = true;
  }
  resultError.value = "";
  try {
    selectedResult.value = await fetchNlpMovieResults(movieId, {
      limit: 50,
      polarity: resultsFilters.polarity,
      status: resultsFilters.status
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
  resultsFilters.polarity = nextFilters.polarity ?? "";
  resultsFilters.status = nextFilters.status ?? "";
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
    ElMessage.success(`分析任务已启动：${result.job_id}`);
    await loadProgress();
  } catch {
    ElMessage.error("启动分析失败");
  } finally {
    busyMovieId.value = null;
  }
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

.movie-list {
  margin-top: 18px;
  display: grid;
  gap: 14px;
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
