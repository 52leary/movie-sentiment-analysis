<template>
  <article class="panel report-card">
    <h3>情感分布占比</h3>
    <div ref="chartRef" class="chart" />
  </article>
</template>

<script setup>
import * as echarts from "echarts";
import { computed, onMounted, onUnmounted, ref, watch } from "vue";

const props = defineProps({
  distribution: {
    type: Object,
    default: () => ({})
  }
});

const chartRef = ref(null);
let chartInstance;
const chartCenter = ["62%", "52%"];

const chartData = computed(() => {
  const positive = Number(props.distribution?.positive?.count || 0);
  const negative = Number(props.distribution?.negative?.count || 0);
  const total = positive + negative;

  return {
    total,
    items: [
      { name: "正向", value: positive, itemStyle: { color: "#20C997" } },
      { name: "负向", value: negative, itemStyle: { color: "#EF4444" } }
    ]
  };
});

watch(
  () => props.distribution,
  () => {
    renderChart();
  },
  { deep: true }
);

onMounted(() => {
  chartInstance = echarts.init(chartRef.value);
  renderChart();
  window.addEventListener("resize", resizeChart);
});

onUnmounted(() => {
  window.removeEventListener("resize", resizeChart);
  chartInstance?.dispose();
});

function renderChart() {
  if (!chartInstance) {
    return;
  }

  const data = chartData.value;
  chartInstance.setOption({
    tooltip: { trigger: "item" },
    legend: { orient: "vertical", left: "left", top: "center" },
    title: [
      {
        text: `${data.total}`,
        left: chartCenter[0],
        top: "43%",
        textAlign: "center",
        textVerticalAlign: "middle",
        textStyle: {
          color: "#1f2937",
          fontSize: 26,
          fontWeight: 700
        },
        z: 10,
        silent: true
      },
      {
        text: "已分析评论",
        left: chartCenter[0],
        top: "55%",
        textAlign: "center",
        textVerticalAlign: "middle",
        textStyle: {
          color: "#8c8c8c",
          fontSize: 12
        },
        z: 10,
        silent: true
      }
    ],
    series: [
      {
        name: "情感分布",
        type: "pie",
        radius: ["45%", "72%"],
        center: chartCenter,
        label: {
          formatter: "{b}\n{d}%",
          color: "#334155",
          fontWeight: 600
        },
        data: data.items
      }
    ]
  });
}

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
