<template>
  <el-drawer
    :model-value="modelValue"
    size="68%"
    :append-to-body="true"
    :destroy-on-close="false"
    @update:model-value="(value) => $emit('update:modelValue', value)"
  >
    <template #header>
      <div class="drawer-header">
        <div>
          <h2>{{ result?.movie?.title || "分析结果" }}</h2>
          <p v-if="isRunning" class="subtitle">分析进行中，结果会跟随轮询自动刷新。</p>
        </div>
        <el-tag effect="plain" :type="statusTagType">{{ currentJobStatus }}</el-tag>
      </div>
    </template>

    <section v-if="loading" class="drawer-state">
      <p>正在拉取结果...</p>
    </section>

    <section v-else-if="error" class="drawer-state">
      <p>{{ error }}</p>
    </section>

    <section v-else-if="result" class="drawer-shell">
      <div class="summary-grid">
        <article v-for="metric in metrics" :key="metric.label" class="summary-card">
          <p>{{ metric.label }}</p>
          <strong>{{ metric.value }}</strong>
        </article>
      </div>

      <p class="formula-note">
        基础分会融合文本情感、SnowNLP 辅助结果与星级参考，帮助度综合分会继续按“有用”反馈强化极性。
      </p>

      <div class="filters-row">
        <el-select
          class="toolbar-select"
          :model-value="currentFilters.polarity"
          placeholder="全部情感"
          @change="handlePolarityChange"
        >
          <el-option label="全部情感" value="" />
          <el-option label="正向" value="POSITIVE" />
          <el-option label="负向" value="NEGATIVE" />
        </el-select>
        <el-select
          class="toolbar-select"
          :model-value="currentFilters.status"
          placeholder="全部状态"
          @change="handleStatusChange"
        >
          <el-option label="全部状态" value="" />
          <el-option label="已完成" value="DONE" />
          <el-option label="失败" value="FAILED" />
          <el-option label="处理中" value="PROCESSING" />
        </el-select>
        <el-select
          class="toolbar-select"
          :model-value="scoreBand"
          placeholder="评分区间"
          @change="handleScoreBandChange"
        >
          <el-option label="全部评分" value="all" />
          <el-option label="高分积极 (0.70~1.00)" value="high_positive" />
          <el-option label="边界摇摆 (0.30~0.70)" value="borderline" />
          <el-option label="低分消极 (0.00~0.30)" value="high_negative" />
        </el-select>
        <el-select
          class="toolbar-select"
          :model-value="currentFilters.sortBy"
          placeholder="排序字段"
          @change="handleSortByChange"
        >
          <el-option label="按分析评分" value="nlp_score" />
          <el-option label="按星级" value="rating_stars" />
          <el-option label="按分析时间" value="nlp_analyzed_at" />
        </el-select>
        <el-select
          class="toolbar-select"
          :model-value="currentFilters.sortOrder"
          placeholder="排序方向"
          @change="handleSortOrderChange"
        >
          <el-option label="降序" value="desc" />
          <el-option label="升序" value="asc" />
        </el-select>
      </div>

      <section v-if="reviews.length" class="review-card-list">
        <article v-for="review in reviews" :key="review.id" class="review-card">
          <header class="review-card__meta">
            <div class="review-card__author">
              <strong>{{ review.author || "匿名用户" }}</strong>
              <span>{{ review.rating_stars ?? "-" }} 星</span>
            </div>
            <div class="review-card__tags">
              <el-tag size="small" :type="statusType(review.nlp_status)">
                {{ formatStatus(review.nlp_status) }}
              </el-tag>
              <el-tag size="small" :type="polarityType(review.nlp_polarity)">
                {{ formatPolarity(review.nlp_polarity) }}
              </el-tag>
            </div>
          </header>

          <div class="review-card__scores">
            <span>融合基础分 {{ formatScore(review.nlp_score) }}</span>
            <span>帮助度综合分 {{ formatScore(review.weighted_sentiment_score) }}</span>
            <span>置信度 {{ formatScore(review.nlp_confidence) }}</span>
          </div>

          <div class="review-card__aux">
            <span>有用 {{ review.useful_count ?? 0 }}</span>
            <span>权重 {{ formatNumber(review.helpfulness_weight) }}</span>
            <span>分析时间 {{ formatDateTime(review.nlp_analyzed_at) }}</span>
          </div>

          <div class="review-card__keywords">
            <el-tag
              v-for="keyword in review.nlp_keywords || []"
              :key="`${review.id}-${keyword}`"
              effect="plain"
              size="small"
            >
              {{ keyword }}
            </el-tag>
            <span v-if="!review.nlp_keywords?.length" class="review-card__placeholder">暂无关键词</span>
          </div>

          <p class="review-card__content">{{ getContentText(review) }}</p>
          <button
            v-if="isLongContent(review)"
            type="button"
            class="review-card__toggle"
            @click="toggleExpanded(review.id)"
          >
            {{ isExpanded(review.id) ? "收起" : "展开全文" }}
          </button>
          <p v-if="review.nlp_error_message" class="review-card__error">
            错误：{{ review.nlp_error_message }}
          </p>
        </article>
      </section>

      <section v-else class="drawer-state empty-state">
        <p>当前筛选条件下暂无结果。</p>
      </section>

      <div class="pagination-row">
        <el-pagination
          layout="sizes, prev, pager, next, total"
          :page-sizes="[10, 20, 50]"
          :current-page="pagination.page"
          :page-size="pagination.pageSize"
          :total="pagination.total"
          @current-change="handlePageChange"
          @size-change="handlePageSizeChange"
        />
      </div>
    </section>

    <section v-else class="drawer-state">
      <p>暂无可展示的结果。</p>
    </section>
  </el-drawer>
</template>

<script setup>
import { computed, ref } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  result: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  error: { type: String, default: "" },
  filters: {
    type: Object,
    default: () => ({
      page: 1,
      pageSize: 10,
      polarity: "",
      status: "",
      sortBy: "nlp_score",
      sortOrder: "desc",
      scoreMin: null,
      scoreMax: null
    })
  }
});

const emit = defineEmits(["update:modelValue", "filter-change"]);
const expandedReviewIds = ref([]);

const currentJobStatus = computed(() => props.result?.summary?.current_job_status || "IDLE");
const isRunning = computed(() => currentJobStatus.value === "STARTED");
const reviews = computed(() =>
  Array.isArray(props.result?.reviews) ? props.result.reviews : []
);

const statusTagType = computed(() => {
  if (currentJobStatus.value === "SUCCESS") {
    return "success";
  }
  if (currentJobStatus.value === "STARTED") {
    return "warning";
  }
  if (currentJobStatus.value === "FAILURE") {
    return "danger";
  }
  return "info";
});

const currentFilters = computed(() => ({
  page: props.filters.page ?? 1,
  pageSize: props.filters.pageSize ?? 10,
  polarity: props.filters.polarity ?? "",
  status: props.filters.status ?? "",
  sortBy: props.filters.sortBy ?? "nlp_score",
  sortOrder: props.filters.sortOrder ?? "desc",
  scoreMin: props.filters.scoreMin ?? null,
  scoreMax: props.filters.scoreMax ?? null
}));

const scoreBand = computed(() => {
  const { scoreMin, scoreMax } = currentFilters.value;
  if (scoreMin === 0.7 && scoreMax === 1) {
    return "high_positive";
  }
  if (scoreMin === 0.3 && scoreMax === 0.7) {
    return "borderline";
  }
  if (scoreMin === 0 && scoreMax === 0.3) {
    return "high_negative";
  }
  return "all";
});

const pagination = computed(() => {
  const data = props.result?.pagination;
  if (!data) {
    return {
      page: currentFilters.value.page,
      pageSize: currentFilters.value.pageSize,
      total: reviews.value.length
    };
  }
  return {
    page: Number(data.page || 1),
    pageSize: Number(data.page_size || currentFilters.value.pageSize),
    total: Number(data.total || 0)
  };
});

const metrics = computed(() => {
  const summary = props.result?.summary || {};
  return [
    { label: "总评论", value: summary.total_reviews ?? 0 },
    { label: "已分析", value: summary.done_reviews ?? 0 },
    { label: "正向", value: summary.positive_reviews ?? 0 },
    { label: "负向", value: summary.negative_reviews ?? 0 },
    { label: "总综合分数", value: formatScore(summary.overall_composite_score) },
    { label: "最近分析", value: formatDateTime(summary.last_analyzed_at) }
  ];
});

function emitFilter(next, resetPage = true) {
  const payload = {
    page: currentFilters.value.page,
    pageSize: currentFilters.value.pageSize,
    polarity: currentFilters.value.polarity,
    status: currentFilters.value.status,
    sortBy: currentFilters.value.sortBy,
    sortOrder: currentFilters.value.sortOrder,
    scoreMin: currentFilters.value.scoreMin,
    scoreMax: currentFilters.value.scoreMax,
    ...next
  };
  if (resetPage) {
    payload.page = 1;
  }
  emit("filter-change", payload);
}

function handlePolarityChange(value) {
  emitFilter({ polarity: value ?? "" });
}

function handleStatusChange(value) {
  emitFilter({ status: value ?? "" });
}

function handleSortByChange(value) {
  emitFilter({ sortBy: value ?? "nlp_score" });
}

function handleSortOrderChange(value) {
  emitFilter({ sortOrder: value ?? "desc" });
}

function handleScoreBandChange(value) {
  if (value === "high_positive") {
    emitFilter({ scoreMin: 0.7, scoreMax: 1.0 });
    return;
  }
  if (value === "borderline") {
    emitFilter({ scoreMin: 0.3, scoreMax: 0.7 });
    return;
  }
  if (value === "high_negative") {
    emitFilter({ scoreMin: 0.0, scoreMax: 0.3 });
    return;
  }
  emitFilter({ scoreMin: null, scoreMax: null });
}

function handlePageChange(page) {
  emitFilter({ page }, false);
}

function handlePageSizeChange(pageSize) {
  emitFilter({ pageSize, page: 1 }, false);
}

function formatScore(value) {
  if (value === null || value === undefined) {
    return "-";
  }
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function formatNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return Number(value).toFixed(2);
}

function formatDateTime(value) {
  if (!value) {
    return "-";
  }
  return String(value).replace("T", " ");
}

function formatPolarity(value) {
  return value === "POSITIVE" ? "正向" : "消极";
}

function polarityType(value) {
  return value === "POSITIVE" ? "success" : "danger";
}

function formatStatus(value) {
  if (value === "DONE") return "已完成";
  if (value === "FAILED") return "失败";
  if (value === "PROCESSING") return "处理中";
  if (value === "PENDING") return "待处理";
  return value || "-";
}

function statusType(value) {
  if (value === "DONE") return "success";
  if (value === "FAILED") return "danger";
  if (value === "PROCESSING") return "warning";
  return "info";
}

function isExpanded(reviewId) {
  return expandedReviewIds.value.includes(reviewId);
}

function toggleExpanded(reviewId) {
  if (isExpanded(reviewId)) {
    expandedReviewIds.value = expandedReviewIds.value.filter((id) => id !== reviewId);
    return;
  }
  expandedReviewIds.value = [...expandedReviewIds.value, reviewId];
}

function isLongContent(review) {
  return (review?.content || "").length > 180;
}

function getContentText(review) {
  const content = review?.content || "";
  if (!isLongContent(review) || isExpanded(review.id)) {
    return content;
  }
  return `${content.slice(0, 180)}...`;
}
</script>

<style scoped>
.drawer-header {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

h2 {
  margin: 0;
  font-size: 22px;
}

.subtitle {
  margin: 8px 0 0;
  color: var(--text-secondary);
  font-size: 13px;
}

.drawer-shell {
  display: grid;
  gap: 18px;
}

.formula-note {
  margin: -4px 0 0;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.6;
}

.summary-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.summary-card {
  border-radius: 12px;
  padding: 12px;
  border: 1px solid rgba(32, 201, 151, 0.2);
  background: rgba(248, 250, 252, 0.92);
}

.summary-card p {
  margin: 0;
  color: var(--text-secondary);
  font-size: 13px;
}

.summary-card strong {
  display: block;
  margin-top: 8px;
  font-size: 20px;
}

.filters-row {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.toolbar-select {
  min-width: 170px;
}

.review-card-list {
  display: grid;
  gap: 12px;
}

.review-card {
  border-radius: 16px;
  border: 1px solid rgba(32, 201, 151, 0.16);
  background: rgba(248, 250, 252, 0.95);
  padding: 14px;
}

.review-card__meta {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.review-card__author {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.review-card__author strong {
  font-size: 16px;
}

.review-card__author span {
  color: var(--text-secondary);
  font-size: 13px;
}

.review-card__tags {
  display: flex;
  gap: 8px;
}

.review-card__scores,
.review-card__aux {
  margin-top: 10px;
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  color: var(--text-secondary);
  font-size: 13px;
}

.review-card__keywords {
  margin-top: 10px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.review-card__placeholder {
  color: var(--text-secondary);
  font-size: 13px;
}

.review-card__content {
  margin: 12px 0 0;
  white-space: pre-wrap;
  line-height: 1.6;
  color: var(--text-primary);
}

.review-card__toggle {
  margin-top: 8px;
  border: none;
  background: transparent;
  color: #1f9d6a;
  font-size: 13px;
  cursor: pointer;
  padding: 0;
}

.review-card__error {
  margin: 8px 0 0;
  color: #d03050;
  font-size: 13px;
}

.pagination-row {
  display: flex;
  justify-content: flex-end;
}

.empty-state {
  min-height: 100px;
}

.drawer-state {
  min-height: 200px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-secondary);
}

@media (max-width: 1100px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .toolbar-select {
    width: 100%;
  }
}

@media (max-width: 720px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }

  .review-card__meta {
    flex-direction: column;
    align-items: flex-start;
  }

  .pagination-row {
    justify-content: center;
  }
}
</style>
