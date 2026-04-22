<template>
  <article class="movie-card">
    <img :src="posterSrc" :alt="displayTitle" loading="lazy" @error="handlePosterError" />
    <div class="meta">
      <div class="meta__title-row">
        <h3>{{ displayTitle }}</h3>
        <el-tag effect="dark" :type="statusTagType">{{ statusLabel }}</el-tag>
      </div>
      <p>豆瓣ID: {{ movie.doubanId }}</p>
      <p>豆瓣评分: {{ movie.rating ?? "-" }}</p>
      <p>本地评论数: {{ movie.reviewCount }}</p>
      <p>最近采集: {{ movie.lastCrawledAt || "-" }}</p>
      <SpiderTaskProgressPanel
        v-if="movie.activeTask"
        class="meta__progress"
        :task="movie.activeTask"
        title="当前任务"
        :subtitle="movie.activeTask.statusText"
        compact
      />
    </div>
    <div class="actions">
      <el-button class="action-btn action-btn--primary" @click="$emit('view-reviews', movie.id)">查看评论</el-button>
      <el-button class="action-btn action-btn--success" @click="$emit('append-task', movie)">追加爬取</el-button>
      <el-button class="action-btn action-btn--danger" @click="$emit('delete-movie', movie)">删除电影</el-button>
    </div>
  </article>
</template>

<script setup>
import { computed, ref, watch } from "vue";

import SpiderTaskProgressPanel from "@/components/movies/SpiderTaskProgressPanel.vue";
import { getSpiderTaskPhaseLabel } from "@/utils/spiderTask";

const FALLBACK_POSTER =
  "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='172' height='248' viewBox='0 0 172 248'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0%25' stop-color='%23eef3ff'/%3E%3Cstop offset='100%25' stop-color='%23d9e7ff'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='172' height='248' rx='18' fill='url(%23g)'/%3E%3Cpath d='M32 176l30-34 22 24 26-31 30 41H32z' fill='%23b7c9ef'/%3E%3Ccircle cx='56' cy='70' r='15' fill='%239cb7e8'/%3E%3Ctext x='86' y='219' text-anchor='middle' font-size='14' font-family='Arial, sans-serif' fill='%2356789f'%3ENo Poster%3C/text%3E%3C/svg%3E";

const props = defineProps({
  movie: { type: Object, required: true }
});

defineEmits(["view-reviews", "append-task", "delete-movie"]);

const posterSrc = ref(FALLBACK_POSTER);
const displayTitle = computed(() => {
  const title = String(props.movie.title || "").trim();
  if (title) {
    return title;
  }
  const doubanId = String(props.movie.doubanId || "").trim();
  return doubanId ? `豆瓣电影 ${doubanId}` : "豆瓣电影";
});
const statusLabel = computed(() => {
  if (props.movie.activeTask) {
    return getSpiderTaskPhaseLabel(props.movie.activeTask);
  }
  const mapping = {
    idle: "空闲",
    pending: "等待中",
    running: "抓取中",
    error: "异常"
  };
  return mapping[String(props.movie.spiderStatus || "").toLowerCase()] || String(props.movie.spiderStatus || "-");
});
const statusTagType = computed(() => {
  const phase = String(props.movie.activeTask?.phase || "").toLowerCase();
  if (phase === "finished") {
    return "success";
  }
  if (phase === "failed" || String(props.movie.spiderStatus || "").toLowerCase() === "error") {
    return "danger";
  }
  if (phase === "pending") {
    return "warning";
  }
  if (phase === "running") {
    return "info";
  }
  return "info";
});

watch(
  () => props.movie.posterUrl,
  (value) => {
    const next = String(value || "").trim();
    posterSrc.value = next || FALLBACK_POSTER;
  },
  { immediate: true }
);

function handlePosterError() {
  if (posterSrc.value !== FALLBACK_POSTER) {
    posterSrc.value = FALLBACK_POSTER;
  }
}
</script>

<style scoped>
.movie-card {
  display: grid;
  grid-template-columns: 86px minmax(0, 1fr) auto;
  gap: 16px;
  border-radius: 14px;
  background: var(--soft-grey);
  padding: 16px;
  border: 1px solid #edf1f8;
}

img {
  width: 86px;
  height: 124px;
  border-radius: 12px;
  object-fit: cover;
  box-shadow: 0 10px 20px rgba(68, 128, 247, 0.14);
}

.meta {
  min-width: 0;
}

.meta__title-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  flex-wrap: wrap;
}

.meta__progress {
  margin-top: 12px;
}

h3 {
  margin: 0 0 8px;
  font-size: 18px;
  line-height: 1.25;
}

p {
  margin: 0 0 6px;
  color: var(--text-secondary);
}

.actions {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 10px;
}

.action-btn {
  margin: 0;
  min-width: 108px;
  font-weight: 600;
  border-radius: 11px;
  border: 1px solid transparent;
}

.action-btn--primary {
  background: linear-gradient(140deg, #4f89f8, #3b73ea);
  color: #fff;
}

.action-btn--success {
  background: #eaf9f4;
  color: #128f68;
  border-color: #a9e9d3;
}

.action-btn--danger {
  background: #ffecef;
  color: #c24862;
  border-color: #ffcad5;
}

.action-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 8px 16px rgba(31, 41, 55, 0.1);
}

@media (max-width: 680px) {
  .movie-card {
    grid-template-columns: 1fr;
  }

  .actions {
    flex-direction: row;
    justify-content: flex-start;
    flex-wrap: wrap;
  }
}
</style>
