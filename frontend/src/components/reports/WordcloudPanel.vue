<template>
  <article class="panel report-card">
    <h3>印象词云</h3>
    <div ref="chartRef" class="chart" />
  </article>
</template>

<script setup>
import * as echarts from "echarts";
import "echarts-wordcloud";
import { onMounted, onUnmounted, ref } from "vue";

import { reportWordcloud } from "@/mock/api";

const chartRef = ref(null);
let chartInstance;

onMounted(() => {
  chartInstance = echarts.init(chartRef.value);
  chartInstance.setOption({
    tooltip: {},
    series: [
      {
        type: "wordCloud",
        gridSize: 14,
        sizeRange: [16, 42],
        rotationRange: [-30, 30],
        textStyle: {
          fontFamily: "Inter, Helvetica Neue, PingFang SC, Microsoft YaHei, sans-serif",
          color: () => {
            const colors = ["#20C997", "#4480F7", "#F97316", "#EF4444"];
            return colors[Math.floor(Math.random() * colors.length)];
          }
        },
        data: reportWordcloud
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
