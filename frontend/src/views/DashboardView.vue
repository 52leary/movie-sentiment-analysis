<template>
  <section class="dashboard-page">
    <header class="dashboard-head">
      <h1 class="page-title">数据看板</h1>
      <p>电影管理 · 爬虫队列 · NLP分析任务</p>
    </header>

    <article v-if="errorMessage" class="panel state-panel">
      <el-alert :title="errorMessage" type="error" :closable="false" show-icon />
    </article>

    <template v-else>
      <OverviewCards :stats="stats" />
      <TrendPanel :stats="stats" :trend="trend" />
      <RecentMovieList :movies="recentMovies" />
    </template>
  </section>
</template>

<script setup>
import { onMounted, ref } from "vue";

import { fetchDashboardRecent, fetchDashboardStats, fetchDashboardTrend } from "@/api/dashboard";
import OverviewCards from "@/components/dashboard/OverviewCards.vue";
import RecentMovieList from "@/components/dashboard/RecentMovieList.vue";
import TrendPanel from "@/components/dashboard/TrendPanel.vue";

const stats = ref({
  total_movies: 0,
  total_reviews: 0,
  analyzed_reviews: 0,
  pending_tasks: 0
});
const trend = ref({
  dates: [],
  series: []
});
const recentMovies = ref([]);
const errorMessage = ref("");

onMounted(async () => {
  try {
    const [statsData, trendData, recentData] = await Promise.all([
      fetchDashboardStats(),
      fetchDashboardTrend(),
      fetchDashboardRecent(5)
    ]);
    stats.value = statsData;
    trend.value = trendData;
    recentMovies.value = recentData.items || [];
  } catch {
    errorMessage.value = "加载 dashboard 数据失败，请稍后重试。";
  }
});
</script>

<style scoped>
.dashboard-head {
  margin-bottom: 16px;
}

p {
  margin: 8px 0 0;
  color: var(--text-secondary);
}

.state-panel {
  padding: 20px;
}
</style>
