<template>
  <el-drawer v-model="open" title="电影评论明细" size="42%">
    <div class="drawer-head">
      <div>
        <p class="drawer-head__label">分页评论</p>
        <strong class="drawer-head__title">第 {{ pagination.page || 1 }} / {{ pagination.total_pages || 1 }} 页</strong>
      </div>
      <div class="drawer-head__meta">
        <span>共 {{ pagination.total || 0 }} 条</span>
        <span>每页 {{ pagination.size || 20 }} 条</span>
      </div>
    </div>
    <SpiderTaskProgressPanel
      v-if="task"
      class="drawer-progress"
      :task="task"
      title="当前电影爬取进度"
      :subtitle="task.statusText"
    />
    <div class="pagination-wrap pagination-wrap--top">
      <el-pagination
        background
        layout="prev, pager, next"
        :current-page="pagination.page || 1"
        :page-size="pagination.size || 20"
        :total="pagination.total || 0"
        @current-change="handlePageChange"
      />
    </div>
    <el-skeleton v-if="loading" :rows="5" animated />
    <div class="reviews">
      <article v-for="item in reviews" :key="item.id" class="review-card">
        <header class="review-card__header">
          <div class="review-card__main">
            <strong class="review-card__author">{{ item.author }}</strong>
            <div class="review-card__meta-row">
              <span class="review-card__badge">{{ formatRating(item.ratingStars) }}</span>
              <span class="review-card__useful">有用 {{ formatUsefulCount(item.usefulCount) }}</span>
            </div>
          </div>
          <div class="review-card__times">
            <span>评论时间 {{ formatDisplayTime(item.publishDatetime || item.publishTime || item.publishTimeRaw) }}</span>
            <span v-if="item.publishDatetime && item.publishTime && item.publishDatetime.slice(0, 10) !== item.publishTime">
              评论日期 {{ item.publishTime }}
            </span>
            <span>采集时间 {{ formatDisplayTime(item.crawledAt) }}</span>
          </div>
        </header>
        <p>{{ item.content }}</p>
      </article>
      <el-empty v-if="!loading && reviews.length === 0" description="暂无评论数据" />
    </div>
    <div class="pagination-wrap">
      <el-pagination
        background
        layout="prev, pager, next"
        :current-page="pagination.page || 1"
        :page-size="pagination.size || 20"
        :total="pagination.total || 0"
        @current-change="handlePageChange"
      />
    </div>
  </el-drawer>
</template>

<script setup>
import { computed, watch } from "vue";

import SpiderTaskProgressPanel from "@/components/movies/SpiderTaskProgressPanel.vue";

const props = defineProps({
  modelValue: { type: Boolean, required: true },
  reviews: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  task: { type: Object, default: null },
  pagination: {
    type: Object,
    default: () => ({
      page: 1,
      size: 20,
      total: 0,
      total_pages: 0
    })
  }
});
const emit = defineEmits(["update:modelValue", "change-page"]);
const open = defineModel({ type: Boolean, default: false });
const reviews = computed(() => props.reviews);
const loading = computed(() => props.loading);
const task = computed(() => props.task);
const pagination = computed(() => props.pagination || {});

watch(
  () => props.modelValue,
  (value) => {
    if (value !== open.value) {
      open.value = value;
    }
  },
  { immediate: true }
);

watch(
  () => open.value,
  (value) => {
    emit("update:modelValue", value);
  }
);

function handlePageChange(nextPage) {
  emit("change-page", nextPage);
}

function formatRating(rating) {
  const value = Number(rating || 0);
  return value > 0 ? `${value} 星` : "未评分";
}

function formatUsefulCount(value) {
  return Math.max(0, Number(value || 0));
}

function formatDisplayTime(value) {
  const text = String(value || "").trim();
  if (!text) {
    return "-";
  }
  return text.replace("T", " ");
}
</script>

<style scoped>
.drawer-head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
  padding: 14px 16px;
  border-radius: 16px;
  background: linear-gradient(180deg, #f9fbff, #f3f7ff);
}

.drawer-head__label {
  margin: 0 0 6px;
  color: var(--text-secondary);
  font-size: 12px;
}

.drawer-head__title {
  color: var(--text-primary);
  font-size: 18px;
}

.drawer-head__meta {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
  color: var(--text-secondary);
  font-size: 13px;
}

.drawer-progress {
  margin-bottom: 16px;
}

.reviews {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.review-card {
  background: #fafbfe;
  border-radius: 16px;
  padding: 14px 16px;
  box-shadow: 0 8px 18px rgba(31, 41, 55, 0.05);
}

.review-card__header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.review-card__main {
  min-width: 0;
}

.review-card__author {
  color: var(--text-primary);
}

.review-card__meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.review-card__badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: 999px;
  background: #e8f2ff;
  color: #3f76eb;
  font-size: 12px;
  font-weight: 700;
}

.review-card__useful {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(247, 176, 67, 0.16);
  color: #bc6c07;
  font-size: 12px;
  font-weight: 700;
}

.review-card__times {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  color: var(--text-secondary);
  font-size: 12px;
  text-align: right;
}

p {
  margin: 0;
  line-height: 1.7;
  color: var(--text-primary);
}

.pagination-wrap {
  display: flex;
  justify-content: flex-end;
  margin-top: 18px;
}

.pagination-wrap--top {
  margin-top: 0;
  margin-bottom: 18px;
}

@media (max-width: 680px) {
  .review-card__header {
    flex-direction: column;
  }

  .review-card__times {
    align-items: flex-start;
  }

  .pagination-wrap {
    justify-content: center;
  }
}
</style>
