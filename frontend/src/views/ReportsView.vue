<template>
  <section>
    <h1 class="page-title">电影口碑可视化分析报告</h1>
    <article class="panel report-hero">
      <img src="https://img3.doubanio.com/view/photo/s_ratio_poster/public/p480747492.jpg" alt="poster" />
      <div>
        <strong>肖申克的救赎 (1994)</strong>
        <p>豆瓣ID: 1292052 · 当前为 Mock 数据展示</p>
      </div>
    </article>
    <section class="grid">
      <SentimentChart />
      <WordcloudPanel />
    </section>
  </section>
</template>

<script setup>
import SentimentChart from "@/components/reports/SentimentChart.vue";
import WordcloudPanel from "@/components/reports/WordcloudPanel.vue";
</script>

<style scoped>
.report-hero {
  margin-top: 16px;
  padding: 16px;
  display: flex;
  gap: 14px;
  align-items: center;
}

.report-hero img {
  width: 62px;
  height: 92px;
  border-radius: 10px;
  object-fit: cover;
}

.report-hero strong {
  font-size: 18px;
}

.report-hero p {
  margin: 4px 0 0;
  color: var(--text-secondary);
}

.grid {
  margin-top: 16px;
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

@media (max-width: 980px) {
  .grid {
    grid-template-columns: 1fr;
  }
}
</style>
