<template>
  <article class="panel list-panel">
    <header>
      <h3>最近添加的电影</h3>
      <a href="#">查看全部</a>
    </header>
    <ul>
      <li v-for="item in recentMovies" :key="item.id">
        <span class="badge" :style="{ backgroundColor: item.accent }" />
        <div>
          <strong>{{ item.title }}</strong>
          <p>{{ item.subtitle }}</p>
        </div>
        <small>评论 {{ item.reviews }}</small>
      </li>
    </ul>
  </article>
</template>

<script setup>
import { recentMovies } from "@/mock/api";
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

a {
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
