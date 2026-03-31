<template>
  <section class="cards-grid">
    <article v-for="item in dashboardCards" :key="item.label" class="overview-card" :style="{ background: item.color }">
      <header>
        <p>{{ item.label }}</p>
        <el-icon>
          <component :is="item.icon" />
        </el-icon>
      </header>
      <h3>{{ item.value }}</h3>
      <div class="line" />
    </article>
  </section>
</template>

<script setup>
import { dashboardCards } from "@/mock/api";
</script>

<style scoped>
.cards-grid {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.overview-card {
  border-radius: var(--card-radius);
  color: #fff;
  padding: 18px;
  box-shadow: var(--card-shadow);
}

header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

header p {
  margin: 0;
  font-size: 14px;
  opacity: 0.95;
}

h3 {
  margin: 14px 0 18px;
  font-size: 28px;
}

.line {
  height: 5px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.35);
}

@media (max-width: 1100px) {
  .cards-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .cards-grid {
    grid-template-columns: 1fr;
  }
}
</style>
