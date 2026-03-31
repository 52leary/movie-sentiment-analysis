<template>
  <section>
    <h1 class="page-title">电影库与爬虫调度</h1>
    <article class="panel movies-shell">
      <div class="action-row">
        <el-button type="primary" size="large" @click="taskDialogOpen = true">新建爬取任务</el-button>
        <el-button color="#F5A623" size="large" @click="showQrcodeNotice">人工扫码验证</el-button>
      </div>
      <div class="cards">
        <MovieCard
          v-for="movie in movies"
          :key="movie.id"
          :movie="movie"
          @view-reviews="reviewDrawerOpen = true"
          @append-task="taskDialogOpen = true"
        />
      </div>
    </article>
    <TaskDialog v-model="taskDialogOpen" @submit="handleTaskSubmit" />
    <ReviewDrawer v-model="reviewDrawerOpen" />
  </section>
</template>

<script setup>
import { ElMessage } from "element-plus";
import { ref } from "vue";

import MovieCard from "@/components/movies/MovieCard.vue";
import ReviewDrawer from "@/components/movies/ReviewDrawer.vue";
import TaskDialog from "@/components/movies/TaskDialog.vue";
import { movies } from "@/mock/api";

const taskDialogOpen = ref(false);
const reviewDrawerOpen = ref(false);

function handleTaskSubmit(payload) {
  ElMessage.success(`任务已创建: ${payload.fetchCount} 条`);
}

function showQrcodeNotice() {
  ElMessage.info("Mock: 已请求扫码二维码。");
}
</script>

<style scoped>
.movies-shell {
  margin-top: 16px;
  padding: 20px;
}

.action-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.cards {
  margin-top: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
</style>
