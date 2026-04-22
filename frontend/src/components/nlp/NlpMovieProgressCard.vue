<template>
  <article class="movie-progress-card">
    <div class="meta">
      <div class="title-row">
        <h3>{{ item.title }}</h3>
        <el-tag effect="plain" :type="tagType">{{ item.current_job_status }}</el-tag>
      </div>
      <p v-if="activeTask">
        任务进度 {{ activeTask.processedReviews + activeTask.failedReviews }}/{{ activeTask.queuedReviews || "-" }}
      </p>
      <p v-else>
        总评论 {{ item.total_reviews }} · 已分析 {{ item.done_reviews }} · 待分析 {{ item.pending_reviews }}
      </p>
      <p>处理中 {{ item.processing_reviews }} · 失败 {{ item.failed_reviews }}</p>
      <p v-if="item.last_analyzed_at" class="time">最近完成 {{ item.last_analyzed_at }}</p>
    </div>
    <div class="actions">
      <el-progress :percentage="progressPercent" color="#20C997" :stroke-width="12" />
      <p class="progress-caption">{{ progressCaption }}</p>
      <div class="button-row">
        <el-button
          type="primary"
          :loading="busyMovieId === item.movie_id"
          :disabled="busyMovieId === item.movie_id || isTaskActive"
          @click="$emit('start', item.movie_id)"
        >
          启动分析
        </el-button>
        <el-button plain :disabled="!canViewResults" @click="$emit('view-results', item.movie_id)">
          查看结果
        </el-button>
        <el-button
          v-if="isTaskActive"
          plain
          type="danger"
          @click="$emit('cancel', activeTask?.jobId)"
        >
          取消分析
        </el-button>
      </div>
    </div>
  </article>
</template>

<script setup>
import { computed } from "vue";

import { isNlpTaskActive, normalizeNlpTask } from "@/utils/nlpTask";

const props = defineProps({
  item: { type: Object, required: true },
  busyMovieId: { type: Number, default: null }
});

defineEmits(["start", "view-results", "cancel"]);

const activeTask = computed(() => normalizeNlpTask(props.item?.active_task));
const isTaskActive = computed(() => isNlpTaskActive(activeTask.value));

const tagType = computed(() => {
  const status = activeTask.value?.status || props.item.current_job_status;
  if (status === "SUCCESS") {
    return "success";
  }
  if (status === "STARTED") {
    return "warning";
  }
  if (status === "FAILURE") {
    return "danger";
  }
  if (status === "CANCELLED") {
    return "info";
  }
  return "info";
});

const progressPercent = computed(() => activeTask.value?.progressPercent ?? Number(props.item.progress_percent || 0));
const progressCaption = computed(() => {
  if (activeTask.value) {
    return activeTask.value.statusText;
  }
  return `累计分析覆盖 ${Number(props.item.progress_percent || 0)}%`;
});

const canViewResults = computed(() => {
  return (
    Number(props.item.done_reviews || 0) > 0 ||
    Number(props.item.processing_reviews || 0) > 0 ||
    Number(props.item.failed_reviews || 0) > 0
  );
});
</script>

<style scoped>
.movie-progress-card {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(240px, 1fr);
  gap: 18px;
  padding: 18px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid rgba(32, 201, 151, 0.18);
  box-shadow: 0 10px 24px rgba(16, 24, 40, 0.08);
}

.title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

h3 {
  margin: 0;
  font-size: 22px;
}

p {
  margin: 8px 0 0;
  color: var(--text-secondary);
}

.time {
  font-size: 13px;
}

.actions {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 14px;
}

.button-row {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.progress-caption {
  margin: -6px 0 0;
  color: var(--text-secondary);
  font-size: 13px;
}

@media (max-width: 900px) {
  .movie-progress-card {
    grid-template-columns: 1fr;
  }

  .title-row {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
