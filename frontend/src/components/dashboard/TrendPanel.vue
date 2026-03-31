<template>
  <section class="trend-grid">
    <article class="panel chart-panel">
      <h3>本周数据吞吐量走势</h3>
      <div ref="chartRef" class="chart" />
    </article>
    <article class="panel stats-grid">
      <div v-for="item in stats" :key="item.label" class="mini-card">
        <i :style="{ backgroundColor: item.color }" />
        <p>{{ item.label }}</p>
        <strong>{{ item.value }}</strong>
      </div>
    </article>
  </section>
</template>

<script setup>
import * as echarts from "echarts";
import { onMounted, onUnmounted, ref } from "vue";

import { dashboardTrend } from "@/mock/api";

const chartRef = ref(null);
let chartInstance;

const stats = [
  { label: "电影总数", value: "128", color: "#4480F7" },
  { label: "评论总数", value: "45210", color: "#F5A623" },
  { label: "已分析", value: "38000", color: "#20C997" },
  { label: "追踪任务", value: "3", color: "#8B5CF6" }
];

onMounted(() => {
  chartInstance = echarts.init(chartRef.value);
  chartInstance.setOption({
    tooltip: { trigger: "axis", borderRadius: 12 },
    legend: { data: ["新增评价数", "新分析数"] },
    grid: { left: 20, right: 20, top: 50, bottom: 20, containLabel: true },
    xAxis: { type: "category", data: dashboardTrend.dates, boundaryGap: false },
    yAxis: { type: "value" },
    series: [
      {
        name: "新增评价数",
        type: "line",
        smooth: true,
        data: dashboardTrend.reviewSeries,
        color: "#4480F7",
        areaStyle: { color: "rgba(68,128,247,0.15)" }
      },
      {
        name: "新分析数",
        type: "line",
        smooth: true,
        data: dashboardTrend.nlpSeries,
        color: "#20C997",
        areaStyle: { color: "rgba(32,201,151,0.14)" }
      }
    ]
  });
  window.addEventListener("resize", resizeChart);
});

onUnmounted(() => {
  window.removeEventListener("resize", resizeChart);
  chartInstance?.dispose();
});

function resizeChart() {
  chartInstance?.resize();
}
</script>

<style scoped>
.trend-grid {
  margin-top: 20px;
  display: grid;
  gap: 20px;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
}

.chart-panel,
.stats-grid {
  padding: 20px;
}

h3 {
  margin: 0;
  font-size: 16px;
}

.chart {
  margin-top: 12px;
  height: 310px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.mini-card {
  background: var(--soft-grey);
  border-radius: 14px;
  padding: 14px;
}

.mini-card i {
  display: inline-block;
  width: 4px;
  height: 14px;
  border-radius: 3px;
}

.mini-card p {
  margin: 8px 0 6px;
  color: var(--text-secondary);
}

.mini-card strong {
  font-size: 30px;
}

@media (max-width: 1100px) {
  .trend-grid {
    grid-template-columns: 1fr;
  }
}
</style>
