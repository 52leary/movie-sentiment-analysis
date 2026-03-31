<template>
  <section class="dashboard-page">
    <header class="dashboard-head">
      <h1 class="page-title">数据看板</h1>
      <p>电影管理 · 爬虫队列 · NLP分析任务</p>
    </header>
    <OverviewCards />
    <TrendPanel />
    <RecentMovieList />
  </section>
</template>

<script setup>
import OverviewCards from "@/components/dashboard/OverviewCards.vue";
import RecentMovieList from "@/components/dashboard/RecentMovieList.vue";
import TrendPanel from "@/components/dashboard/TrendPanel.vue";
</script>

<style scoped>
.dashboard-head {
  margin-bottom: 16px;
}

p {
  margin: 8px 0 0;
  color: var(--text-secondary);
}
</style>
