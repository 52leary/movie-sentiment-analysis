<template>
  <article class="panel hero-card">
    <div v-if="movie.poster_url" class="poster">
      <img :src="movie.poster_url" :alt="movie.title || 'movie poster'" />
    </div>
    <div v-else class="poster poster--placeholder">
      <span>{{ posterFallback }}</span>
    </div>

    <div class="meta">
      <h2>
        {{ movie.title || "未命名电影" }}
        <small v-if="movie.release_year">({{ movie.release_year }})</small>
      </h2>
      <p class="subline">
        <span v-if="movie.douban_id">豆瓣 ID: {{ movie.douban_id }}</span>
        <span v-if="movie.rating !== null && movie.rating !== undefined">豆瓣评分: {{ formatRating(movie.rating) }}</span>
      </p>
      <p class="desc">
        报告中的总综合分数会综合当前全部评论进度，并对已分析评论叠加“有用数”权重，适合快速判断整部电影的当前口碑温度。
      </p>
    </div>
  </article>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  movie: {
    type: Object,
    default: () => ({})
  }
});

const posterFallback = computed(() => {
  const title = String(props.movie?.title || "").trim();
  if (!title) {
    return "MOVIE";
  }
  return title.slice(0, 1).toUpperCase();
});

function formatRating(value) {
  const number = Number(value);
  if (Number.isNaN(number)) {
    return "-";
  }
  return number.toFixed(1);
}
</script>

<style scoped>
.hero-card {
  margin-top: 16px;
  padding: 18px;
  display: flex;
  gap: 16px;
  align-items: center;
  background:
    radial-gradient(circle at top left, rgba(68, 128, 247, 0.12), transparent 40%),
    linear-gradient(135deg, rgba(255, 255, 255, 0.98), rgba(248, 251, 255, 0.95));
}

.poster {
  width: 86px;
  height: 126px;
  border-radius: 12px;
  overflow: hidden;
  flex-shrink: 0;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.15);
}

.poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.poster--placeholder {
  display: grid;
  place-items: center;
  background: linear-gradient(145deg, rgba(68, 128, 247, 0.82), rgba(32, 201, 151, 0.7));
  color: #ffffff;
  font-size: 22px;
  font-weight: 700;
}

.meta {
  min-width: 0;
}

h2 {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  color: var(--text-primary);
}

h2 small {
  margin-left: 8px;
  font-size: 16px;
  font-weight: 500;
  color: var(--text-secondary);
}

.subline {
  margin: 10px 0 0;
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
  color: var(--text-secondary);
}

.desc {
  margin: 10px 0 0;
  color: #3b4252;
}

@media (max-width: 760px) {
  .hero-card {
    align-items: flex-start;
  }

  .poster {
    width: 72px;
    height: 106px;
  }

  h2 {
    font-size: 20px;
  }
}
</style>
