<template>
  <article class="panel report-card">
    <h3>情感分布占比</h3>
    <div ref="chartRef" class="chart" />
  </article>
</template>

<script setup>
import * as echarts from "echarts";
import { onMounted, onUnmounted, ref } from "vue";

const chartRef = ref(null);
let chartInstance;

onMounted(() => {
  chartInstance = echarts.init(chartRef.value);
  chartInstance.setOption({
    tooltip: { trigger: "item" },
    legend: { orient: "vertical", left: "left" },
    series: [
      {
        name: "情感分布",
        type: "pie",
        radius: ["45%", "72%"],
        data: [
          { value: 80.5, name: "positive", itemStyle: { color: "#20C997" } },
          { value: 15.0, name: "neutral", itemStyle: { color: "#94A3B8" } },
          { value: 4.5, name: "negative", itemStyle: { color: "#EF4444" } }
        ]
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
.report-card {
  padding: 20px;
}

h3 {
  margin: 0;
}

.chart {
  margin-top: 12px;
  height: 320px;
}
</style>
