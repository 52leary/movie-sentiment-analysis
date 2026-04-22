<template>
  <article class="panel report-card">
    <h3>印象词云</h3>
    <div v-if="hasWords" ref="chartRef" class="chart" />
    <div v-else class="empty-tip">暂无词云数据</div>
  </article>
</template>

<script setup>
import * as echarts from "echarts";
import "echarts-wordcloud";
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";

const props = defineProps({
  words: {
    type: Array,
    default: () => []
  }
});

const chartRef = ref(null);
let chartInstance;
const hasWords = computed(() => Array.isArray(props.words) && props.words.length > 0);

watch(
  () => props.words,
  async () => {
    await nextTick();
    renderChart();
  },
  { deep: true }
);

onMounted(() => {
  renderChart();
  window.addEventListener("resize", resizeChart);
});

onUnmounted(() => {
  window.removeEventListener("resize", resizeChart);
  chartInstance?.dispose();
});

function renderChart() {
  if (!hasWords.value) {
    chartInstance?.dispose();
    chartInstance = undefined;
    return;
  }
  if (!chartRef.value) {
    return;
  }
  if (!chartInstance) {
    chartInstance = echarts.init(chartRef.value);
  }

  const palette = ["#20C997", "#4480F7", "#F97316", "#EF4444", "#0EA5A8"];
  const data = props.words.map((item, index) => ({
    name: item.name,
    value: item.value,
    textStyle: {
      color: palette[index % palette.length]
    }
  }));

  chartInstance.setOption({
    tooltip: {},
    series: [
      {
        type: "wordCloud",
        gridSize: 14,
        sizeRange: [16, 42],
        rotationRange: [-25, 25],
        textStyle: {
          fontFamily: "Inter, Helvetica Neue, PingFang SC, Microsoft YaHei, sans-serif"
        },
        data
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

.empty-tip {
  margin-top: 12px;
  min-height: 320px;
  border-radius: 14px;
  display: grid;
  place-items: center;
  color: var(--text-secondary);
  background: rgba(245, 247, 250, 0.86);
}
</style>
