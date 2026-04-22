<template>
  <section class="reports-page">
    <h1 v-if="showTitle" class="page-title">{{ pageTitle }}</h1>

    <article v-if="movies.length" class="panel report-toolbar">
      <div class="toolbar-label">选择电影</div>
      <div class="toolbar-controls">
        <el-select
          :model-value="selectedMovieId"
          value-key="id"
          class="movie-select"
          placeholder="请选择电影"
          @change="handleMovieChange"
        >
          <el-option v-for="movie in movies" :key="movie.id" :label="movie.title" :value="movie.id" />
        </el-select>
        <el-button class="view-results-btn" type="primary" :disabled="!selectedMovieId" @click="handleViewResults">
          查看评论
        </el-button>
        <el-button @click="handleRetry">刷新报告</el-button>
      </div>
    </article>

    <article v-if="viewState === 'loading'" class="panel state-card">
      <el-skeleton :rows="5" animated />
      <p>正在加载报告数据...</p>
    </article>

    <article v-else-if="viewState === 'error'" class="panel state-card">
      <el-alert :title="errorMessage" type="error" :closable="false" show-icon />
      <el-button class="retry-btn" @click="handleRetry">重试</el-button>
    </article>

    <article v-else-if="viewState === 'empty'" class="panel state-card">
      <el-empty :description="emptyDescription" />
    </article>

    <template v-else>
      <ReportHeroCard :movie="overview.movie" />
      <ReportSummaryCards :summary="overview.summary" />

      <section class="grid">
        <SentimentChart :distribution="overview.sentiment_distribution" />
        <WordcloudPanel :words="overview.wordcloud" />
      </section>

      <RepresentativeReviews :reviews="overview.representative_reviews" />
    </template>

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
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";

import { fetchMovies } from "@/api/movies";
import { fetchNlpMovieResults } from "@/api/nlp";
import { fetchReportOverview } from "@/api/reports";
import NlpResultsDrawer from "@/components/nlp/NlpResultsDrawer.vue";
import ReportHeroCard from "@/components/reports/ReportHeroCard.vue";
import ReportSummaryCards from "@/components/reports/ReportSummaryCards.vue";
import RepresentativeReviews from "@/components/reports/RepresentativeReviews.vue";
import SentimentChart from "@/components/reports/SentimentChart.vue";
import WordcloudPanel from "@/components/reports/WordcloudPanel.vue";

defineProps({
  pageTitle: {
    type: String,
    default: "电影口碑可视化分析报告"
  },
  showTitle: {
    type: Boolean,
    default: true
  }
});

const movies = ref([]);
const selectedMovieId = ref(null);
const overview = ref(null);
const loading = ref(true);
const loadingOverview = ref(false);
const errorMessage = ref("");
const resultDrawerVisible = ref(false);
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
let pollTimer = null;

const LOAD_ERROR_MESSAGE = "加载分析报告失败，请稍后重试。";
const EMPTY_MOVIES_MESSAGE = "暂无可分析电影";
const EMPTY_REPORT_MESSAGE = "当前电影暂无已分析评论，请先在 NLP 页面发起分析。";

const viewState = computed(() => {
  if (loading.value || (loadingOverview.value && !overview.value)) {
    return "loading";
  }
  if (errorMessage.value) {
    return "error";
  }
  if (!movies.value.length) {
    return "empty";
  }
  if (!overview.value || Number(overview.value.summary?.done_reviews || 0) <= 0) {
    return "empty";
  }
  return "ready";
});

const emptyDescription = computed(() => {
  if (!movies.value.length) {
    return EMPTY_MOVIES_MESSAGE;
  }
  return EMPTY_REPORT_MESSAGE;
});

onMounted(async () => {
  await loadInitialData();
  pollTimer = window.setInterval(syncRunningResult, 5000);
});

onBeforeUnmount(() => {
  if (pollTimer) {
    window.clearInterval(pollTimer);
  }
});

async function loadInitialData() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const data = await fetchMovies(1, 100);
    movies.value = data.items || [];
    if (!movies.value.length) {
      selectedMovieId.value = null;
      overview.value = null;
      return;
    }

    if (!movies.value.some((movie) => movie.id === selectedMovieId.value)) {
      selectedMovieId.value = movies.value[0].id;
    }
    await loadOverview(selectedMovieId.value, { showLoading: false });
  } catch {
    overview.value = null;
    errorMessage.value = LOAD_ERROR_MESSAGE;
  } finally {
    loading.value = false;
  }
}

async function loadOverview(movieId, { showLoading = true } = {}) {
  if (!movieId) {
    overview.value = null;
    return;
  }

  if (showLoading) {
    loadingOverview.value = true;
  }
  errorMessage.value = "";
  try {
    overview.value = await fetchReportOverview(movieId);
  } catch {
    overview.value = null;
    errorMessage.value = LOAD_ERROR_MESSAGE;
  } finally {
    if (showLoading) {
      loadingOverview.value = false;
    }
  }
}

async function loadResults(movieId, { silent = false } = {}) {
  if (!movieId) {
    return;
  }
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

async function syncRunningResult() {
  if (!resultDrawerVisible.value || !selectedMovieId.value) {
    return;
  }
  if (selectedResult.value?.summary?.current_job_status === "STARTED") {
    await loadResults(selectedMovieId.value, { silent: true });
  }
}

async function handleMovieChange(movieId) {
  selectedMovieId.value = Number(movieId);
  await loadOverview(selectedMovieId.value);
}

async function handleViewResults() {
  if (!selectedMovieId.value) {
    return;
  }
  resultDrawerVisible.value = true;
  await loadResults(selectedMovieId.value);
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

async function handleRetry() {
  if (!movies.value.length) {
    await loadInitialData();
    return;
  }
  await loadOverview(selectedMovieId.value);
}
</script>

<style scoped>
.reports-page {
  padding-bottom: 24px;
}

.report-toolbar {
  margin-top: 16px;
  padding: 14px 16px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.toolbar-label {
  font-weight: 600;
  color: var(--text-secondary);
}

.toolbar-controls {
  display: flex;
  align-items: center;
  gap: 12px;
}

.view-results-btn {
  min-width: 108px;
}

.movie-select {
  width: 280px;
}

.state-card {
  margin-top: 16px;
  padding: 28px;
  display: grid;
  gap: 14px;
  justify-items: center;
  text-align: center;
}

.state-card p {
  margin: 0;
  color: var(--text-secondary);
}

.retry-btn {
  min-width: 110px;
}

.grid {
  margin-top: 16px;
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

@media (max-width: 980px) {
  .report-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .toolbar-controls {
    width: 100%;
  }

  .movie-select {
    flex: 1;
    min-width: 0;
  }

  .grid {
    grid-template-columns: 1fr;
  }
}
</style>
