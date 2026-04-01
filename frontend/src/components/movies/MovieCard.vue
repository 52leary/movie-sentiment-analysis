<template>
  <article class="movie-card">
    <img :src="movie.posterUrl" :alt="movie.title" />
    <div class="meta">
      <h3>{{ movie.title }}</h3>
      <p>豆瓣ID: {{ movie.doubanId }}</p>
      <p>本地评论数: {{ movie.reviewCount }}</p>
      <el-tag effect="dark" type="info">{{ movie.spiderStatus }}</el-tag>
    </div>
    <div class="actions">
      <el-button text type="primary" @click="$emit('view-reviews', movie.id)">查看评论</el-button>
      <el-button text type="success" @click="$emit('append-task', movie)">追加爬取</el-button>
      <el-button text type="danger" @click="$emit('delete-movie', movie)">删除电影</el-button>
    </div>
  </article>
</template>

<script setup>
defineProps({
  movie: { type: Object, required: true }
});

defineEmits(["view-reviews", "append-task", "delete-movie"]);
</script>

<style scoped>
.movie-card {
  display: grid;
  grid-template-columns: 86px minmax(0, 1fr) auto;
  gap: 16px;
  border-radius: 14px;
  background: var(--soft-grey);
  padding: 16px;
}

img {
  width: 86px;
  height: 124px;
  border-radius: 12px;
  object-fit: cover;
}

h3 {
  margin: 0 0 8px;
}

p {
  margin: 0 0 6px;
  color: var(--text-secondary);
}

.actions {
  display: flex;
  flex-direction: column;
  justify-content: center;
}

@media (max-width: 680px) {
  .movie-card {
    grid-template-columns: 1fr;
  }

  .actions {
    flex-direction: row;
    justify-content: flex-start;
  }
}
</style>
