<template>
  <article class="panel list-panel">
    <header>
      <h3>最近添加的电影</h3>
      <router-link to="/movies">查看全部</router-link>
    </header>
    <ul v-if="items.length">
      <li v-for="item in items" :key="item.id">
        <span class="badge" :style="{ backgroundColor: item.accent }" />
        <div>
          <strong>{{ item.title }}</strong>
          <p>{{ item.subtitle }}</p>
        </div>
        <small>评论 {{ item.reviews }}</small>
      </li>
    </ul>
    <el-empty v-else description="暂无最近电影数据" />
  </article>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  movies: {
    type: Array,
    default: () => []
  }
});

const accentPalette = ["#4480F7", "#F5A623", "#20C997", "#8B5CF6", "#5B8FF9"];

const items = computed(() =>
  props.movies.map((movie, index) => ({
    id: movie.id,
    title: movie.title,
    subtitle: buildSubtitle(movie),
    reviews: Number(movie.review_count || 0),
    accent: accentPalette[index % accentPalette.length]
  }))
);

function buildSubtitle(movie) {
  const timeValue = movie.last_crawled_at || movie.created_at;
  const label = timeValue ? formatDateTime(timeValue) : "尚未采集";
  return `豆瓣ID ${movie.douban_id || "-"} | ${label}`;
}

function formatDateTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  const hour = `${date.getHours()}`.padStart(2, "0");
  const minute = `${date.getMinutes()}`.padStart(2, "0");
  return `${month}-${day} ${hour}:${minute}`;
}
</script>

<style scoped>
.list-panel {
  margin-top: 20px;
  padding: 20px;
}

header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

h3 {
  margin: 0;
}

:deep(a) {
  color: var(--primary-blue);
  font-weight: 600;
}

ul {
  list-style: none;
  padding: 0;
  margin: 14px 0 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

li {
  display: grid;
  grid-template-columns: 12px minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  background: var(--soft-grey);
  border-radius: 12px;
  padding: 12px 14px;
}

.badge {
  width: 12px;
  height: 12px;
  border-radius: 4px;
}

strong {
  display: block;
}

p {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--text-secondary);
}

small {
  color: var(--text-secondary);
}
</style>
