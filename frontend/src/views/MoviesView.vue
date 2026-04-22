<template>
  <section>
    <h1 class="page-title">电影库与爬虫调度</h1>
    <article class="panel movies-shell">
      <div class="action-row">
        <el-button class="header-action header-action--primary" size="large" @click="openTaskDialog('create')">
          新建爬取任务
        </el-button>
        <el-button class="header-action header-action--warning" size="large" @click="requestAuthSession">
          人工扫码验证
        </el-button>
        <el-button class="header-action header-action--guest" size="large" @click="openGuestTaskDialog">
          免登录爬取
        </el-button>
      </div>

      <div v-if="currentTask || currentGuestTask" class="task-stack">
        <SpiderTaskProgressPanel
          v-if="currentTask"
          class="current-task-card"
          :task="currentTask"
          title="当前爬取任务"
          :subtitle="currentTaskSubtitle"
          :transport-label="currentTaskTransportLabel"
        />
        <GuestSpiderTaskPanel
          v-if="currentGuestTask"
          class="current-task-card"
          :task="currentGuestTask"
          title="免登录代理任务"
          :subtitle="currentGuestTaskSubtitle"
          :transport-label="currentGuestTaskTransportLabel"
        />
      </div>

      <div v-if="canRetryCurrentTask" class="retry-row">
        <el-button class="header-action header-action--success" size="large" @click="retryCurrentTask">
          失败后继续续爬
        </el-button>
      </div>

      <div class="cards">
        <MovieCard
          v-for="movie in movies"
          :key="movie.id"
          :movie="movie"
          @view-reviews="openReviewDrawer"
          @append-task="openTaskDialog('append', movie)"
          @delete-movie="handleDeleteMovie"
        />
      </div>
    </article>

    <TaskDialog
      v-model="taskDialogOpen"
      :mode="taskDialogMode"
      :movie="selectedTaskMovie"
      @submit="handleTaskSubmit"
    />
    <GuestTaskDialog v-model="guestTaskDialogOpen" @submit="handleGuestTaskSubmit" />
    <SpiderAuthDialog
      v-model="qrcodeDialogOpen"
      :loading="qrcodeLoading"
      :qrcode-data="qrcodeData"
      :status-phase="authPhase"
      :status-text="authMessage"
    />
    <ReviewDrawer
      v-model="reviewDrawerOpen"
      :loading="reviewsLoading"
      :reviews="reviews"
      :task="currentReviewTask"
      :pagination="reviewPagination"
      @change-page="handleReviewPageChange"
    />
  </section>
</template>

<script setup>
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

import {
  appendSpiderTask,
  buildGuestSpiderEventStreamUrl,
  buildMoviePosterUrl,
  buildSpiderEventStreamUrl,
  createGuestSpiderTask,
  createSpiderTask,
  deleteMovie,
  fetchGuestSpiderTaskStatus,
  fetchMovieReviews,
  fetchMovies,
  fetchSpiderAuthSession,
  fetchSpiderAuthStatus,
  fetchSpiderTaskStatus,
  retrySpiderTask,
  startSpiderAuthSession
} from "@/api/movies";
import GuestSpiderTaskPanel from "@/components/movies/GuestSpiderTaskPanel.vue";
import GuestTaskDialog from "@/components/movies/GuestTaskDialog.vue";
import MovieCard from "@/components/movies/MovieCard.vue";
import ReviewDrawer from "@/components/movies/ReviewDrawer.vue";
import SpiderAuthDialog from "@/components/movies/SpiderAuthDialog.vue";
import SpiderTaskProgressPanel from "@/components/movies/SpiderTaskProgressPanel.vue";
import TaskDialog from "@/components/movies/TaskDialog.vue";
import { isSpiderTaskActive, normalizeSpiderTask } from "@/utils/spiderTask";

const ACTIVE_SPIDER_TASK_STORAGE_KEY = "movies.activeSpiderTask";
const ACTIVE_GUEST_SPIDER_TASK_STORAGE_KEY = "movies.activeGuestSpiderTask";

const movies = ref([]);
const reviews = ref([]);
const taskDialogOpen = ref(false);
const taskDialogMode = ref("create");
const selectedTaskMovie = ref(null);
const guestTaskDialogOpen = ref(false);
const reviewDrawerOpen = ref(false);
const reviewsLoading = ref(false);
const reviewPagination = ref({
  page: 1,
  size: 20,
  total: 0,
  total_pages: 0
});
const currentReviewMovieId = ref(null);
const qrcodeDialogOpen = ref(false);
const qrcodeLoading = ref(false);
const qrcodeData = ref("");
const authSessionId = ref("");
const authPhase = ref("IDLE");
const authMessage = ref("请先扫码登录豆瓣。");
const currentTask = ref(null);
const currentGuestTask = ref(null);
const taskTransportMode = ref("");
const guestTaskTransportMode = ref("");

const currentTaskMovie = computed(() => findMovieById(currentTask.value?.movieId));
const currentGuestTaskMovie = computed(() => findMovieById(currentGuestTask.value?.movieId));
const currentTaskSubtitle = computed(() => currentTaskMovie.value?.title || currentTask.value?.statusText || "");
const currentGuestTaskSubtitle = computed(
  () => currentGuestTaskMovie.value?.title || currentGuestTask.value?.statusText || ""
);
const currentTaskTransportLabel = computed(() => resolveTransportLabel(taskTransportMode.value));
const currentGuestTaskTransportLabel = computed(() => resolveTransportLabel(guestTaskTransportMode.value));
const canRetryCurrentTask = computed(() => {
  if (!currentTask.value) {
    return false;
  }
  return (
    currentTask.value.phase === "failed" &&
    Number(currentTask.value.targetCount || 0) > Number(currentTask.value.insertedCount || 0)
  );
});
const currentReviewTask = computed(() => {
  if (currentTask.value?.movieId === currentReviewMovieId.value && isSpiderTaskActive(currentTask.value)) {
    return currentTask.value;
  }
  if (currentGuestTask.value?.movieId === currentReviewMovieId.value && isSpiderTaskActive(currentGuestTask.value)) {
    return currentGuestTask.value;
  }
  const movie = findMovieById(currentReviewMovieId.value);
  return movie?.activeTask || movie?.activeGuestTask || null;
});

let spiderEventSource = null;
let guestEventSource = null;
let authPollingTimer = null;
let taskPollingTimer = null;
let guestTaskPollingTimer = null;
let trackedTaskId = "";
let trackedGuestTaskId = "";
let lastTerminalNoticeKey = "";
let lastGuestTerminalNoticeKey = "";

onMounted(async () => {
  await loadMovies();
  await refreshAuthStatus();
  await restoreRecentTask();
  await restoreRecentGuestTask();
});

onBeforeUnmount(() => {
  closeEventSource();
  closeGuestEventSource();
  stopAuthPolling();
  stopTaskPolling();
  stopGuestTaskPolling();
});

async function loadMovies() {
  try {
    const data = await fetchMovies(1, 20);
    movies.value = (data.items || []).map(mapMovieItem);
    refreshTaskFromMovies(currentTask, "activeTask");
    refreshTaskFromMovies(currentGuestTask, "activeGuestTask");
  } catch {
    movies.value = [];
    ElMessage.error("拉取电影列表失败，请检查后端是否运行。");
  }
}

function mapMovieItem(item) {
  return {
    id: item.id,
    title: String(item.title || "").trim() || `豆瓣电影 ${item.douban_id}`,
    doubanId: item.douban_id,
    reviewCount: item.review_count,
    spiderStatus: item.spider_status,
    rating: item.rating,
    lastCrawledAt: item.last_crawled_at,
    posterUrl: item.poster_url ? buildMoviePosterUrl(item.id, item.last_crawled_at || "") : "",
    activeTask: normalizeSpiderTask(item.active_task),
    activeGuestTask: normalizeSpiderTask(item.active_guest_task)
  };
}

function refreshTaskFromMovies(taskRef, movieTaskKey) {
  if (!taskRef.value?.taskId) {
    return;
  }
  const refreshed = findMovieById(taskRef.value.movieId)?.[movieTaskKey];
  if (refreshed && refreshed.taskId === taskRef.value.taskId) {
    taskRef.value = refreshed;
  }
}

function findMovieById(movieId) {
  if (!movieId) {
    return null;
  }
  return movies.value.find((movie) => movie.id === movieId) || null;
}

function resolveTransportLabel(mode) {
  const labels = {
    sse: "SSE 实时",
    polling: "轮询兜底",
    restore: "页面恢复",
    snapshot: "状态快照"
  };
  return labels[mode] || "";
}

function openTaskDialog(mode, movie = null) {
  taskDialogMode.value = mode;
  selectedTaskMovie.value = movie;
  taskDialogOpen.value = true;
}

function openGuestTaskDialog() {
  guestTaskDialogOpen.value = true;
}

async function handleTaskSubmit(payload) {
  const authorized = await ensureAuthorizedBeforeTask();
  if (!authorized) {
    return;
  }

  try {
    const task =
      payload.mode === "append"
        ? await appendSpiderTask(payload.movieId, { fetch_count: payload.fetchCount })
        : await createSpiderTask({
            target_url: payload.targetUrl,
            fetch_count: payload.fetchCount
          });

    await handleTaskSnapshot(task, { refreshOnTerminal: false });
    await activateTaskTracking(task.task_id, { initialTask: task, mode: "sse" });
    await loadMovies();
    ElMessage.success(
      task.merged_into_existing_task
        ? `已并入当前任务，目标已追加 ${payload.fetchCount} 条`
        : payload.mode === "append"
          ? `追加任务已提交: ${payload.fetchCount} 条`
          : `新建任务已提交: ${payload.fetchCount} 条`
    );
  } catch (error) {
    if (isAuthRequiredError(error)) {
      ElMessage.warning("请先扫码登录豆瓣后再开始爬取。");
      await requestAuthSession();
      return;
    }
    ElMessage.error(payload.mode === "append" ? "追加任务创建失败，请稍后重试。" : "任务创建失败，请稍后重试。");
  }
}

async function handleGuestTaskSubmit(payload) {
  try {
    const task = await createGuestSpiderTask({
      target_url: payload.targetUrl
    });
    await handleGuestTaskSnapshot(task, { refreshOnTerminal: false });
    await activateGuestTaskTracking(task.task_id, { initialTask: task, mode: "sse" });
    await loadMovies();
    ElMessage.success("免登录任务已提交。");
  } catch {
    ElMessage.error("免登录任务创建失败，请稍后重试。");
  }
}

async function retryCurrentTask() {
  if (!currentTask.value?.taskId) {
    return;
  }

  const authorized = await ensureAuthorizedBeforeTask();
  if (!authorized) {
    return;
  }

  try {
    const task = await retrySpiderTask(currentTask.value.taskId);
    await handleTaskSnapshot(task, { refreshOnTerminal: false });
    await activateTaskTracking(task.task_id, { initialTask: task, mode: "sse" });
    await loadMovies();
    ElMessage.success("已按剩余数量重新续爬。");
  } catch (error) {
    if (isAuthRequiredError(error)) {
      ElMessage.warning("请先扫码登录豆瓣后再开始爬取。");
      await requestAuthSession();
      return;
    }
    ElMessage.error("续爬任务创建失败，请稍后重试。");
  }
}

async function ensureAuthorizedBeforeTask() {
  try {
    const status = await fetchSpiderAuthStatus();
    applyAuthSnapshot(status);
    if (status.status === "AUTHORIZED") {
      return true;
    }
  } catch {
    authPhase.value = "INVALID";
    authMessage.value = "认证状态校验失败，请重新扫码。";
  }

  ElMessage.warning("请先扫码登录豆瓣后再开始爬取。");
  await requestAuthSession();
  return false;
}

async function refreshAuthStatus() {
  try {
    const status = await fetchSpiderAuthStatus();
    applyAuthSnapshot(status);
  } catch {
    authPhase.value = "INVALID";
    authMessage.value = "暂时无法校验豆瓣登录态。";
  }
}

async function requestAuthSession() {
  qrcodeLoading.value = true;
  qrcodeDialogOpen.value = true;
  try {
    const session = await startSpiderAuthSession();
    applyAuthSnapshot(session);
    if (session.session_id) {
      startAuthPolling(session.session_id);
    }
  } catch {
    authPhase.value = "FAILED";
    authMessage.value = "二维码获取失败，请稍后重试。";
    ElMessage.error("二维码获取失败。");
  } finally {
    qrcodeLoading.value = false;
  }
}

async function activateTaskTracking(taskId, options = {}) {
  if (!taskId) {
    return;
  }
  trackedTaskId = taskId;
  closeEventSource();
  stopTaskPolling();

  const initialTask = normalizeSpiderTask(options.initialTask);
  if (initialTask) {
    await handleTaskSnapshot(initialTask, { refreshOnTerminal: false });
  } else {
    try {
      const restored = await fetchAndHandleTaskStatus(taskId, { silent: true, refreshOnTerminal: false });
      if (!restored) {
        return;
      }
    } catch {
      return;
    }
  }

  if (!currentTask.value || currentTask.value.taskId !== taskId) {
    return;
  }
  if (!isSpiderTaskActive(currentTask.value)) {
    taskTransportMode.value = options.mode || "snapshot";
    trackedTaskId = "";
    return;
  }

  startSpiderEventStream(taskId, options.mode || "sse");
}

function startSpiderEventStream(taskId, mode = "sse") {
  closeEventSource();
  stopTaskPolling();
  const EventSourceCtor = window.EventSource || globalThis.EventSource;
  if (typeof EventSourceCtor !== "function") {
    startTaskPolling(taskId, "polling");
    return;
  }

  taskTransportMode.value = mode;
  spiderEventSource = new EventSourceCtor(buildSpiderEventStreamUrl(taskId));
  spiderEventSource.addEventListener("spider_update", async (event) => {
    await handleTaskSnapshot(JSON.parse(event.data));
  });
  spiderEventSource.onerror = () => {
    closeEventSource();
    if (currentTask.value?.taskId === taskId && isSpiderTaskActive(currentTask.value)) {
      startTaskPolling(taskId, "polling");
    }
  };
}

function closeEventSource() {
  if (spiderEventSource) {
    spiderEventSource.close();
    spiderEventSource = null;
  }
}

function startTaskPolling(taskId, mode = "polling") {
  stopTaskPolling();
  taskTransportMode.value = mode;

  const poll = async () => {
    if (trackedTaskId !== taskId) {
      return;
    }
    try {
      const snapshot = await fetchAndHandleTaskStatus(taskId, { silent: true });
      if (snapshot && isSpiderTaskActive(snapshot)) {
        taskPollingTimer = window.setTimeout(poll, 2500);
      }
    } catch (error) {
      if (error?.response?.status === 404) {
        clearPersistedTask(ACTIVE_SPIDER_TASK_STORAGE_KEY);
        trackedTaskId = "";
        taskTransportMode.value = "";
        return;
      }
      if (currentTask.value?.taskId === taskId && isSpiderTaskActive(currentTask.value)) {
        taskPollingTimer = window.setTimeout(poll, 4000);
      }
    }
  };

  void poll();
}

function stopTaskPolling() {
  if (taskPollingTimer) {
    window.clearTimeout(taskPollingTimer);
    taskPollingTimer = null;
  }
}

async function fetchAndHandleTaskStatus(taskId, options = {}) {
  const task = await fetchSpiderTaskStatus(taskId);
  return handleTaskSnapshot(task, options);
}

async function handleTaskSnapshot(taskLike, options = {}) {
  const snapshot = normalizeSpiderTask(taskLike);
  if (!snapshot?.taskId) {
    return null;
  }

  currentTask.value = snapshot;
  syncTaskIntoMovies(snapshot, "activeTask", { updateSpiderStatus: true });

  if (isSpiderTaskActive(snapshot)) {
    persistActiveTask(ACTIVE_SPIDER_TASK_STORAGE_KEY, snapshot);
    if (!taskTransportMode.value) {
      taskTransportMode.value = "snapshot";
    }
    return snapshot;
  }

  clearPersistedTask(ACTIVE_SPIDER_TASK_STORAGE_KEY);
  trackedTaskId = "";
  closeEventSource();
  stopTaskPolling();
  taskTransportMode.value = "";

  const noticeKey = `${snapshot.taskId}:${snapshot.phase}:${snapshot.updatedAt || snapshot.timestamp}`;
  if (!options.silent && noticeKey !== lastTerminalNoticeKey) {
    lastTerminalNoticeKey = noticeKey;
    if (snapshot.phase === "finished") {
      ElMessage.success(buildTaskResultMessage(snapshot));
    } else if (snapshot.phase === "failed") {
      ElMessage.error(buildTaskResultMessage(snapshot));
    } else if (snapshot.phase === "cancelled") {
      ElMessage.warning(snapshot.message || "任务已取消。");
    }
  }

  if (options.refreshOnTerminal !== false) {
    await loadMovies();
    if (reviewDrawerOpen.value && currentReviewMovieId.value) {
      await loadReviews(reviewPagination.value.page || 1);
    }
  }

  return snapshot;
}

async function activateGuestTaskTracking(taskId, options = {}) {
  if (!taskId) {
    return;
  }
  trackedGuestTaskId = taskId;
  closeGuestEventSource();
  stopGuestTaskPolling();

  const initialTask = normalizeSpiderTask(options.initialTask);
  if (initialTask) {
    await handleGuestTaskSnapshot(initialTask, { refreshOnTerminal: false });
  } else {
    try {
      const restored = await fetchAndHandleGuestTaskStatus(taskId, {
        silent: true,
        refreshOnTerminal: false
      });
      if (!restored) {
        return;
      }
    } catch {
      return;
    }
  }

  if (!currentGuestTask.value || currentGuestTask.value.taskId !== taskId) {
    return;
  }
  if (!isSpiderTaskActive(currentGuestTask.value)) {
    guestTaskTransportMode.value = options.mode || "snapshot";
    trackedGuestTaskId = "";
    return;
  }

  startGuestSpiderEventStream(taskId, options.mode || "sse");
}

function startGuestSpiderEventStream(taskId, mode = "sse") {
  closeGuestEventSource();
  stopGuestTaskPolling();
  const EventSourceCtor = window.EventSource || globalThis.EventSource;
  if (typeof EventSourceCtor !== "function") {
    startGuestTaskPolling(taskId, "polling");
    return;
  }

  guestTaskTransportMode.value = mode;
  guestEventSource = new EventSourceCtor(buildGuestSpiderEventStreamUrl(taskId));
  guestEventSource.addEventListener("guest_spider_update", async (event) => {
    await handleGuestTaskSnapshot(JSON.parse(event.data));
  });
  guestEventSource.onerror = () => {
    closeGuestEventSource();
    if (currentGuestTask.value?.taskId === taskId && isSpiderTaskActive(currentGuestTask.value)) {
      startGuestTaskPolling(taskId, "polling");
    }
  };
}

function closeGuestEventSource() {
  if (guestEventSource) {
    guestEventSource.close();
    guestEventSource = null;
  }
}

function startGuestTaskPolling(taskId, mode = "polling") {
  stopGuestTaskPolling();
  guestTaskTransportMode.value = mode;

  const poll = async () => {
    if (trackedGuestTaskId !== taskId) {
      return;
    }
    try {
      const snapshot = await fetchAndHandleGuestTaskStatus(taskId, { silent: true });
      if (snapshot && isSpiderTaskActive(snapshot)) {
        guestTaskPollingTimer = window.setTimeout(poll, 2500);
      }
    } catch (error) {
      if (error?.response?.status === 404) {
        clearPersistedTask(ACTIVE_GUEST_SPIDER_TASK_STORAGE_KEY);
        trackedGuestTaskId = "";
        guestTaskTransportMode.value = "";
        return;
      }
      if (currentGuestTask.value?.taskId === taskId && isSpiderTaskActive(currentGuestTask.value)) {
        guestTaskPollingTimer = window.setTimeout(poll, 4000);
      }
    }
  };

  void poll();
}

function stopGuestTaskPolling() {
  if (guestTaskPollingTimer) {
    window.clearTimeout(guestTaskPollingTimer);
    guestTaskPollingTimer = null;
  }
}

async function fetchAndHandleGuestTaskStatus(taskId, options = {}) {
  const task = await fetchGuestSpiderTaskStatus(taskId);
  return handleGuestTaskSnapshot(task, options);
}

async function handleGuestTaskSnapshot(taskLike, options = {}) {
  const snapshot = normalizeSpiderTask(taskLike);
  if (!snapshot?.taskId) {
    return null;
  }

  currentGuestTask.value = snapshot;
  syncTaskIntoMovies(snapshot, "activeGuestTask");

  if (isSpiderTaskActive(snapshot)) {
    persistActiveTask(ACTIVE_GUEST_SPIDER_TASK_STORAGE_KEY, snapshot);
    if (!guestTaskTransportMode.value) {
      guestTaskTransportMode.value = "snapshot";
    }
    return snapshot;
  }

  clearPersistedTask(ACTIVE_GUEST_SPIDER_TASK_STORAGE_KEY);
  trackedGuestTaskId = "";
  closeGuestEventSource();
  stopGuestTaskPolling();
  guestTaskTransportMode.value = "";

  const noticeKey = `${snapshot.taskId}:${snapshot.phase}:${snapshot.updatedAt || snapshot.timestamp}`;
  if (!options.silent && noticeKey !== lastGuestTerminalNoticeKey) {
    lastGuestTerminalNoticeKey = noticeKey;
    if (snapshot.phase === "finished") {
      ElMessage.success(buildTaskResultMessage(snapshot));
    } else if (snapshot.phase === "failed") {
      ElMessage.error(buildTaskResultMessage(snapshot));
    } else if (snapshot.phase === "cancelled") {
      ElMessage.warning(snapshot.message || "免登录任务已取消。");
    }
  }

  if (options.refreshOnTerminal !== false) {
    await loadMovies();
    if (reviewDrawerOpen.value && currentReviewMovieId.value) {
      await loadReviews(reviewPagination.value.page || 1);
    }
  }

  return snapshot;
}

function syncTaskIntoMovies(snapshot, taskKey, options = {}) {
  if (!snapshot?.movieId) {
    return;
  }
  movies.value = movies.value.map((movie) => {
    if (movie.id !== snapshot.movieId) {
      return movie;
    }
    const nextMovie = {
      ...movie,
      [taskKey]: isSpiderTaskActive(snapshot) ? snapshot : null
    };
    if (options.updateSpiderStatus) {
      nextMovie.spiderStatus = snapshot.phase === "failed" ? "error" : isSpiderTaskActive(snapshot) ? snapshot.status : "idle";
    }
    return nextMovie;
  });
}

function buildTaskResultMessage(snapshot) {
  const processedCount = Number(snapshot.processedReviews ?? snapshot.insertedCount ?? 0);
  const progress =
    snapshot.targetCount > 0
      ? `目标 ${snapshot.targetCount} 条，已处理 ${processedCount} 条，新增 ${snapshot.insertedCount} 条`
      : `已处理 ${processedCount} 条`;
  const flags = [
    snapshot.resumed ? "含续爬" : "",
    snapshot.recoveryMode ? "恢复模式" : "",
    snapshot.failedPages > 0 ? `失败页 ${snapshot.failedPages}` : "",
    snapshot.failedCount > 0 && snapshot.failedPages <= 0 ? `失败页 ${snapshot.failedCount}` : ""
  ]
    .filter(Boolean)
    .join("，");
  return `${snapshot.message || snapshot.statusText}，${progress}${flags ? `，${flags}` : ""}`;
}

async function restoreRecentTask() {
  await restoreTaskFromStorage({
    storageKey: ACTIVE_SPIDER_TASK_STORAGE_KEY,
    movieTaskKey: "activeTask",
    fetchStatus: fetchAndHandleTaskStatus,
    activate: activateTaskTracking
  });
}

async function restoreRecentGuestTask() {
  await restoreTaskFromStorage({
    storageKey: ACTIVE_GUEST_SPIDER_TASK_STORAGE_KEY,
    movieTaskKey: "activeGuestTask",
    fetchStatus: fetchAndHandleGuestTaskStatus,
    activate: activateGuestTaskTracking
  });
}

async function restoreTaskFromStorage({ storageKey, movieTaskKey, fetchStatus, activate }) {
  const stored = readPersistedTask(storageKey);
  const activeTasks = movies.value
    .map((movie) => movie[movieTaskKey])
    .filter(Boolean)
    .sort((left, right) => String(right.updatedAt || "").localeCompare(String(left.updatedAt || "")));

  if (stored?.taskId) {
    const matched = activeTasks.find((task) => task.taskId === stored.taskId);
    if (matched) {
      await activate(matched.taskId, { initialTask: matched, mode: "restore" });
      return;
    }

    try {
      const snapshot = await fetchStatus(stored.taskId, { silent: true, refreshOnTerminal: false });
      if (snapshot && isSpiderTaskActive(snapshot)) {
        await activate(snapshot.taskId, { initialTask: snapshot, mode: "restore" });
      }
      return;
    } catch {
      clearPersistedTask(storageKey);
    }
  }

  if (activeTasks[0]?.taskId) {
    await activate(activeTasks[0].taskId, { initialTask: activeTasks[0], mode: "restore" });
  }
}

function persistActiveTask(storageKey, snapshot) {
  try {
    window.localStorage.setItem(
      storageKey,
      JSON.stringify({
        taskId: snapshot.taskId,
        movieId: snapshot.movieId,
        updatedAt: snapshot.updatedAt
      })
    );
  } catch {
    // ignore storage failures in restricted environments
  }
}

function readPersistedTask(storageKey) {
  try {
    const raw = window.localStorage.getItem(storageKey);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function clearPersistedTask(storageKey) {
  try {
    window.localStorage.removeItem(storageKey);
  } catch {
    // ignore storage failures in restricted environments
  }
}

function startAuthPolling(sessionId) {
  stopAuthPolling();
  authSessionId.value = sessionId;
  authPollingTimer = window.setTimeout(() => pollAuthSession(sessionId), 1200);
}

function stopAuthPolling() {
  if (authPollingTimer) {
    window.clearTimeout(authPollingTimer);
    authPollingTimer = null;
  }
}

async function pollAuthSession(sessionId) {
  try {
    const snapshot = await fetchSpiderAuthSession(sessionId);
    applyAuthSnapshot(snapshot);
    if (isTerminalAuthStatus(snapshot.status)) {
      await refreshAuthStatus();
      if (snapshot.status === "AUTHORIZED") {
        ElMessage.success("豆瓣登录成功，可以开始爬取。");
        window.setTimeout(() => {
          qrcodeDialogOpen.value = false;
        }, 1200);
      } else if (snapshot.status === "EXPIRED") {
        ElMessage.warning("二维码已失效，请重新获取。");
      } else if (snapshot.status === "FAILED") {
        ElMessage.error(snapshot.message || "扫码认证失败，请重试。");
      }
      stopAuthPolling();
      return;
    }
  } catch {
    authPhase.value = "FAILED";
    authMessage.value = "认证状态轮询失败，请稍后重试。";
    stopAuthPolling();
    return;
  }

  authPollingTimer = window.setTimeout(() => pollAuthSession(sessionId), 2000);
}

function applyAuthSnapshot(snapshot) {
  if (!snapshot) {
    return;
  }
  authSessionId.value = snapshot.session_id || authSessionId.value;
  qrcodeData.value = snapshot.qrcode || "";
  authPhase.value = snapshot.status || "IDLE";
  authMessage.value = snapshot.message || "等待扫码认证。";
}

function isTerminalAuthStatus(status) {
  return ["AUTHORIZED", "EXPIRED", "INVALID", "FAILED"].includes(String(status || "").toUpperCase());
}

function isAuthRequiredError(error) {
  return error?.response?.status === 409 && error?.response?.data?.message === "auth_required";
}

async function openReviewDrawer(movieId) {
  currentReviewMovieId.value = movieId;
  reviewDrawerOpen.value = true;
  await loadReviews(1);
}

async function loadReviews(page = 1) {
  if (!currentReviewMovieId.value) {
    return;
  }
  reviewsLoading.value = true;
  try {
    const data = await fetchMovieReviews(currentReviewMovieId.value, page, 20);
    reviews.value = (data.items || []).map((item) => ({
      id: item.id,
      author: item.author,
      content: item.content,
      ratingStars: item.rating_stars,
      usefulCount: item.useful_count ?? 0,
      publishTime: item.publish_time || "-",
      publishDatetime: item.publish_datetime || "",
      publishTimeRaw: item.publish_time_raw || "",
      crawledAt: item.crawled_at || "-",
      crawlerSource: item.crawler_source || "",
      commentBucket: item.comment_bucket || ""
    }));
    reviewPagination.value = {
      page: data.pagination?.page || page,
      size: data.pagination?.size || 20,
      total: data.pagination?.total || 0,
      total_pages: data.pagination?.total_pages || 0
    };
  } catch {
    reviews.value = [];
    reviewPagination.value = {
      page,
      size: 20,
      total: 0,
      total_pages: 0
    };
    ElMessage.error("评论加载失败。");
  } finally {
    reviewsLoading.value = false;
  }
}

async function handleReviewPageChange(page) {
  await loadReviews(page);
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
      reviews.value = [];
      reviewPagination.value = {
        page: 1,
        size: 20,
        total: 0,
        total_pages: 0
      };
    }
    if (currentTask.value?.movieId === movie.id) {
      clearPersistedTask(ACTIVE_SPIDER_TASK_STORAGE_KEY);
      trackedTaskId = "";
      closeEventSource();
      stopTaskPolling();
      taskTransportMode.value = "";
      currentTask.value = null;
    }
    if (currentGuestTask.value?.movieId === movie.id) {
      clearPersistedTask(ACTIVE_GUEST_SPIDER_TASK_STORAGE_KEY);
      trackedGuestTaskId = "";
      closeGuestEventSource();
      stopGuestTaskPolling();
      guestTaskTransportMode.value = "";
      currentGuestTask.value = null;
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
  padding: 22px;
}

.action-row {
  display: flex;
  justify-content: flex-start;
  gap: 14px;
  flex-wrap: wrap;
}

.task-stack {
  margin-top: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.current-task-card {
  margin-top: 0;
}

.retry-row {
  margin-top: 12px;
}

.cards {
  margin-top: 22px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.header-action {
  margin: 0;
  min-width: 152px;
  border-radius: 12px;
  font-weight: 700;
  border: 1px solid transparent;
  box-shadow: 0 8px 16px rgba(31, 41, 55, 0.08);
}

.header-action--primary {
  color: #fff;
  background: linear-gradient(145deg, #4f89f8, #3f76eb);
}

.header-action--warning {
  color: #fff;
  background: linear-gradient(145deg, #f7b043, #ef8e17);
}

.header-action--guest {
  color: #fff;
  background: linear-gradient(145deg, #19b8b1, #118f98);
}

.header-action--success {
  color: #fff;
  background: linear-gradient(145deg, #35d7a4, #1fb584);
}

.header-action:hover {
  transform: translateY(-1px);
  box-shadow: 0 12px 20px rgba(31, 41, 55, 0.12);
}

.header-action:active {
  transform: translateY(0);
  box-shadow: 0 6px 14px rgba(31, 41, 55, 0.1);
}
</style>
