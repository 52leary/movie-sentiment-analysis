<template>
  <section class="summary-grid">
    <article v-for="item in cards" :key="item.key" class="panel summary-card">
      <p>{{ item.label }}</p>
      <strong>{{ item.value }}</strong>
    </article>
  </section>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  summary: {
    type: Object,
    default: () => ({})
  }
});

const cards = computed(() => [
  {
    key: "total_reviews",
    label: "总评论数",
    value: Number(props.summary?.total_reviews || 0)
  },
  {
    key: "done_reviews",
    label: "已分析评论",
    value: Number(props.summary?.done_reviews || 0)
  },
  {
    key: "positive_reviews",
    label: "正向评论",
    value: Number(props.summary?.positive_reviews || 0)
  },
  {
    key: "negative_reviews",
    label: "负向评论",
    value: Number(props.summary?.negative_reviews || 0)
  },
  {
    key: "overall_composite_score",
    label: "总综合分数",
    value: formatScore(props.summary?.overall_composite_score)
  },
  {
    key: "last_analyzed_at",
    label: "最近分析时间",
    value: formatDatetime(props.summary?.last_analyzed_at)
  }
]);

function formatScore(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function formatDatetime(value) {
  if (!value) {
    return "-";
  }
  return String(value).replace("T", " ");
}
</script>

<style scoped>
.summary-grid {
  margin-top: 16px;
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.summary-card {
  padding: 16px;
  background: rgba(255, 255, 255, 0.96);
}

p {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
}

strong {
  display: block;
  margin-top: 8px;
  font-size: 28px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.15;
}

@media (max-width: 1020px) {
  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }
}
</style>
