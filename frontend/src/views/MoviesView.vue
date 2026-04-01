<template>
  <section>
    <h1 class="page-title">电影库与爬虫调度</h1>
    <article class="panel movies-shell">
      <div class="action-row">
        <el-button type="primary" size="large" @click="taskDialogOpen = true">新建爬取任务</el-button>
        <el-button color="#F5A623" size="large" @click="requestQrcode">人工扫码验证</el-button>
      </div>
      <div class="cards">
        <MovieCard
          v-for="movie in movies"
          :key="movie.id"
          :movie="movie"
          @view-reviews="openReviewDrawer"
          @append-task="taskDialogOpen = true"
          @delete-movie="handleDeleteMovie"
        />
      </div>
    </article>
    <TaskDialog v-model="taskDialogOpen" @submit="handleTaskSubmit" />
    <SpiderAuthDialog
      v-model="qrcodeDialogOpen"
      :loading="qrcodeLoading"
      :qrcode-data="qrcodeData"
      :status-phase="spiderPhase"
      :status-text="spiderMessage"
    />
    <ReviewDrawer
      v-model="reviewDrawerOpen"
      :loading="reviewsLoading"
      :reviews="reviews"
      :start-from-latest="reviewStartFromLatest"
      @apply-start-from-latest="applyReviewStart"
    />
  </section>
</template>

<script setup>
import { ElMessage, ElMessageBox } from "element-plus";
import { onBeforeUnmount, onMounted, ref } from "vue";

import {
  buildSpiderEventStreamUrl,
  createSpiderTask,
  deleteMovie,
  fetchMovieReviews,
  fetchMovies,
  fetchSpiderQrcode
} from "@/api/movies";
import MovieCard from "@/components/movies/MovieCard.vue";
import ReviewDrawer from "@/components/movies/ReviewDrawer.vue";
import SpiderAuthDialog from "@/components/movies/SpiderAuthDialog.vue";
import TaskDialog from "@/components/movies/TaskDialog.vue";

const movies = ref([]);
const reviews = ref([]);
const taskDialogOpen = ref(false);
const reviewDrawerOpen = ref(false);
const reviewsLoading = ref(false);
const reviewStartFromLatest = ref(1);
const currentReviewMovieId = ref(null);
const qrcodeDialogOpen = ref(false);
const qrcodeLoading = ref(false);
const qrcodeData = ref("");
const spiderPhase = ref("pending");
const spiderMessage = ref("等待创建任务...");
let spiderEventSource = null;

onMounted(async () => {
  await loadMovies();
});

onBeforeUnmount(() => {
  closeEventSource();
});

async function loadMovies() {
  try {
    const data = await fetchMovies(1, 20);
    movies.value = (data.items || []).map((item) => ({
      id: item.id,
      title: item.title,
      doubanId: item.douban_id,
      reviewCount: item.review_count,
      spiderStatus: item.spider_status,
      posterUrl: item.poster_url || "https://via.placeholder.com/86x124?text=No+Poster"
    }));
  } catch {
    movies.value = [];
    ElMessage.error("拉取电影列表失败，请检查后端是否运行。");
  }
}

async function handleTaskSubmit(payload) {
  try {
    const task = await createSpiderTask({
      target_url: payload.targetUrl,
      fetch_count: payload.fetchCount
    });
    spiderMessage.value = `任务已创建：${task.task_id}`;
    spiderPhase.value = "pending";
    qrcodeDialogOpen.value = true;
    await requestQrcode();
    startSpiderEventStream(task.task_id);
    await loadMovies();
    ElMessage.success(`任务已创建: ${payload.fetchCount} 条`);
  } catch {
    ElMessage.error("任务创建失败，请稍后重试。");
  }
}

async function requestQrcode() {
  qrcodeLoading.value = true;
  try {
    qrcodeData.value = await fetchSpiderQrcode();
    spiderPhase.value = "qrcode_ready";
    spiderMessage.value = "请使用手机扫码，完成后会自动挂载 Cookie。";
    qrcodeDialogOpen.value = true;
  } catch {
    ElMessage.error("二维码获取失败。");
  } finally {
    qrcodeLoading.value = false;
  }
}

function startSpiderEventStream(taskId) {
  closeEventSource();
  const url = buildSpiderEventStreamUrl(taskId);
  spiderEventSource = new EventSource(url);
  spiderEventSource.addEventListener("spider_update", async (event) => {
    const data = JSON.parse(event.data);
    spiderPhase.value = data.phase || "pending";
    spiderMessage.value = data.message || "";
    if (data.qrcode) {
      qrcodeData.value = data.qrcode;
      qrcodeDialogOpen.value = true;
    }
    if (data.phase === "cookie_mounted") {
      ElMessage.success("Cookie 挂载成功，后台继续抓取中。");
      setTimeout(() => {
        qrcodeDialogOpen.value = false;
      }, 1200);
    }
    if (data.phase === "finished") {
      ElMessage.success(`爬取完成，新增 ${data.inserted_count || 0} 条。`);
      closeEventSource();
      await loadMovies();
    }
    if (data.phase === "failed") {
      ElMessage.error(data.error || "爬取失败");
      closeEventSource();
    }
  });
  spiderEventSource.onerror = () => {
    closeEventSource();
  };
}

function closeEventSource() {
  if (spiderEventSource) {
    spiderEventSource.close();
    spiderEventSource = null;
  }
}

async function openReviewDrawer(movieId) {
  currentReviewMovieId.value = movieId;
  reviewStartFromLatest.value = 1;
  reviewDrawerOpen.value = true;
  await loadReviews();
}

async function loadReviews() {
  if (!currentReviewMovieId.value) {
    return;
  }
  reviewsLoading.value = true;
  try {
    const data = await fetchMovieReviews(currentReviewMovieId.value, 1, 50, reviewStartFromLatest.value);
    reviews.value = (data.items || []).map((item) => ({
      id: item.id,
      author: item.author,
      content: item.content,
      publishTime: item.publish_time || "-"
    }));
  } catch {
    reviews.value = [];
    ElMessage.error("评论加载失败。");
  } finally {
    reviewsLoading.value = false;
  }
}

async function applyReviewStart(value) {
  reviewStartFromLatest.value = Math.max(1, Number(value) || 1);
  await loadReviews();
}

async function handleDeleteMovie(movie) {
  try {
    await ElMessageBox.confirm(
      `确认删除《${movie.title}》吗？这会删除电影、评论和爬取任务记录。`,
      "删除确认",
      {
        type: "warning",
        confirmButtonText: "删除",
        cancelButtonText: "取消"
      }
    );
  } catch {
    return;
  }

  try {
    await deleteMovie(movie.id);
    ElMessage.success("电影已删除");
    if (currentReviewMovieId.value === movie.id) {
      reviewDrawerOpen.value = false;
      currentReviewMovieId.value = null;
      reviewStartFromLatest.value = 1;
      reviews.value = [];
    }
    await loadMovies();
  } catch {
    ElMessage.error("删除失败，请稍后重试。");
  }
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
