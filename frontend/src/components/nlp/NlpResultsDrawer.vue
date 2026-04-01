<template>
  <el-drawer
    :model-value="modelValue"
    size="60%"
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

      <div class="filters-row">
        <div class="filter-group">
          <span>情绪筛选</span>
          <el-radio-group :model-value="filters.polarity" @change="handlePolarityChange">
            <el-radio-button label="">全部</el-radio-button>
            <el-radio-button label="POSITIVE">正向</el-radio-button>
            <el-radio-button label="NEUTRAL">中性</el-radio-button>
            <el-radio-button label="NEGATIVE">消极</el-radio-button>
          </el-radio-group>
        </div>
        <div class="filter-group">
          <span>状态筛选</span>
          <el-radio-group :model-value="filters.status" @change="handleStatusChange">
            <el-radio-button label="">全部</el-radio-button>
            <el-radio-button label="DONE">已完成</el-radio-button>
            <el-radio-button label="FAILED">失败</el-radio-button>
            <el-radio-button label="PROCESSING">处理中</el-radio-button>
          </el-radio-group>
        </div>
      </div>

      <el-table :data="result.reviews || []" stripe class="reviews-table">
        <el-table-column prop="author" label="作者" width="120" />
        <el-table-column prop="rating_stars" label="星级" width="80" />
        <el-table-column prop="nlp_status" label="状态" width="110" />
        <el-table-column prop="nlp_polarity" label="情感标签" width="110" />
        <el-table-column prop="nlp_score" label="分数" width="90" />
        <el-table-column label="关键词" min-width="180">
          <template #default="{ row }">{{ formatKeywords(row.nlp_keywords) }}</template>
        </el-table-column>
        <el-table-column prop="content" label="评论内容" min-width="260" show-overflow-tooltip />
        <el-table-column prop="nlp_analyzed_at" label="分析时间" width="180" />
        <el-table-column prop="nlp_error_message" label="错误信息" min-width="180" show-overflow-tooltip />
      </el-table>
    </section>

    <section v-else class="drawer-state">
      <p>暂无可展示的结果。</p>
    </section>
  </el-drawer>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  result: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  error: { type: String, default: "" },
  filters: {
    type: Object,
    default: () => ({ polarity: "", status: "" })
  }
});

const emit = defineEmits(["update:modelValue", "filter-change"]);

const currentJobStatus = computed(() => props.result?.summary?.current_job_status || "IDLE");
const isRunning = computed(() => currentJobStatus.value === "STARTED");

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

function formatKeywords(keywords) {
  if (!Array.isArray(keywords) || keywords.length === 0) {
    return "-";
  }
  return keywords.join(" / ");
}

function handlePolarityChange(value) {
  emit("filter-change", {
    polarity: value ?? "",
    status: props.filters.status ?? ""
  });
}

function handleStatusChange(value) {
  emit("filter-change", {
    polarity: props.filters.polarity ?? "",
    status: value ?? ""
  });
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
  gap: 16px;
}

.summary-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(5, minmax(0, 1fr));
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

.reviews-table {
  width: 100%;
}

.filters-row {
  display: grid;
  gap: 10px;
}

.filter-group {
  display: grid;
  gap: 8px;
}

.filter-group span {
  color: var(--text-secondary);
  font-size: 13px;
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
}
</style>
