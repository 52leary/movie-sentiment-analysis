<template>
  <section class="cards-grid">
    <article
      v-for="item in cards"
      :key="item.label"
      class="overview-card"
      :style="{ background: item.color }"
    >
      <header>
        <p>{{ item.label }}</p>
        <el-icon>
          <component :is="item.icon" />
        </el-icon>
      </header>
      <h3>{{ item.value }}<small>{{ item.unit }}</small></h3>
      <div class="line" />
    </article>
  </section>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  stats: {
    type: Object,
    default: () => ({})
  }
});

const cards = computed(() => {
  const totalReviews = Number(props.stats.total_reviews || 0);
  const analyzedReviews = Number(props.stats.analyzed_reviews || 0);
  const coverage = totalReviews > 0 ? ((analyzedReviews / totalReviews) * 100).toFixed(1) : "0.0";

  return [
    { label: "电影管理", value: Number(props.stats.total_movies || 0), unit: "部", color: "#4480F7", icon: "Film" },
    { label: "爬虫队列", value: Number(props.stats.pending_tasks || 0), unit: "个", color: "#F5A623", icon: "Connection" },
    { label: "NLP分析任务", value: analyzedReviews, unit: "条", color: "#20C997", icon: "DataAnalysis" },
    { label: "系统看板", value: coverage, unit: "%", color: "#8B5CF6", icon: "PieChart" }
  ];
});
</script>

<style scoped>
.cards-grid {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.overview-card {
  border-radius: var(--card-radius);
  color: #fff;
  padding: 18px;
  box-shadow: var(--card-shadow);
}

header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

header p {
  margin: 0;
  font-size: 14px;
  opacity: 0.95;
}

h3 {
  margin: 14px 0 18px;
  font-size: 28px;
  display: flex;
  align-items: baseline;
  gap: 6px;
}

h3 small {
  font-size: 14px;
  opacity: 0.9;
}

.line {
  height: 5px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.35);
}

@media (max-width: 1100px) {
  .cards-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .cards-grid {
    grid-template-columns: 1fr;
  }
}
</style>
