<template>
  <article class="guest-panel" :class="`guest-panel--${tone}`">
    <div class="guest-panel__head">
      <div>
        <p class="guest-panel__eyebrow">{{ title }}</p>
        <strong class="guest-panel__title">{{ subtitle || task.statusText }}</strong>
      </div>
      <div class="guest-panel__badges">
        <span class="guest-panel__badge">{{ phaseLabel }}</span>
        <span v-if="transportLabel" class="guest-panel__badge guest-panel__badge--ghost">{{ transportLabel }}</span>
      </div>
    </div>
    <p class="guest-panel__status">{{ task.statusText }}</p>
    <div class="guest-panel__meter">
      <span class="guest-panel__meter-fill" :style="meterStyle" />
    </div>
    <div class="guest-panel__meta">
      <span>已处理 {{ task.processedReviews }} / {{ task.targetCount || "-" }}</span>
      <span>新增 {{ task.insertedCount }}</span>
      <span v-if="task.failedPages > 0">失败页 {{ task.failedPages }}</span>
      <span v-if="updatedAt">更新于 {{ updatedAt }}</span>
    </div>
    <div class="guest-panel__buckets">
      <div v-for="bucket in task.bucketProgress" :key="bucket.code" class="guest-panel__bucket">
        <span>{{ bucket.label }}</span>
        <strong>{{ bucket.finishedPages }}/{{ bucket.requestedPages }}</strong>
      </div>
    </div>
  </article>
</template>

<script setup>
import { computed } from "vue";

import {
  formatSpiderTaskTime,
  getSpiderTaskPhaseLabel,
  getSpiderTaskTone
} from "@/utils/spiderTask";

const props = defineProps({
  task: { type: Object, required: true },
  title: { type: String, default: "免登录代理任务" },
  subtitle: { type: String, default: "" },
  transportLabel: { type: String, default: "" }
});

const tone = computed(() => getSpiderTaskTone(props.task));
const phaseLabel = computed(() => getSpiderTaskPhaseLabel(props.task));
const updatedAt = computed(() => formatSpiderTaskTime(props.task?.updatedAt));
const meterStyle = computed(() => ({
  width: `${Math.max(0, Math.min(100, Number(props.task?.progressPercent || 0)))}%`
}));
</script>

<style scoped>
.guest-panel {
  border-radius: 18px;
  padding: 16px 18px;
  border: 1px solid rgba(17, 143, 152, 0.16);
  background:
    radial-gradient(circle at top right, rgba(23, 176, 171, 0.14), transparent 34%),
    linear-gradient(180deg, #fcffff, #f2fbfb);
  box-shadow: 0 10px 24px rgba(18, 62, 76, 0.08);
}

.guest-panel--pending {
  border-color: rgba(61, 173, 168, 0.2);
}

.guest-panel--running {
  border-color: rgba(17, 143, 152, 0.24);
}

.guest-panel--finished {
  border-color: rgba(32, 201, 151, 0.22);
  background:
    radial-gradient(circle at top right, rgba(32, 201, 151, 0.14), transparent 34%),
    linear-gradient(180deg, #fbfffd, #eefcf7);
}

.guest-panel--failed {
  border-color: rgba(214, 69, 93, 0.2);
  background:
    radial-gradient(circle at top right, rgba(214, 69, 93, 0.12), transparent 34%),
    linear-gradient(180deg, #fffdfd, #fff3f5);
}

.guest-panel__head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.guest-panel__eyebrow {
  margin: 0 0 6px;
  font-size: 12px;
  color: var(--text-secondary);
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.guest-panel__title {
  display: block;
  color: var(--text-primary);
  font-size: 18px;
  line-height: 1.35;
}

.guest-panel__badges {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.guest-panel__badge {
  display: inline-flex;
  align-items: center;
  padding: 6px 10px;
  border-radius: 999px;
  background: rgba(17, 143, 152, 0.12);
  color: #0f7f88;
  font-size: 12px;
  font-weight: 700;
}

.guest-panel__badge--ghost {
  background: rgba(31, 41, 55, 0.06);
  color: var(--text-secondary);
}

.guest-panel__status {
  margin: 12px 0 10px;
  color: var(--text-primary);
  font-weight: 600;
}

.guest-panel__meter {
  overflow: hidden;
  height: 12px;
  border-radius: 999px;
  background: rgba(18, 62, 76, 0.08);
}

.guest-panel__meter-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #24c0c5, #118f98);
}

.guest-panel__meta {
  margin-top: 12px;
  display: flex;
  gap: 10px 14px;
  flex-wrap: wrap;
  color: var(--text-secondary);
  font-size: 13px;
}

.guest-panel__buckets {
  margin-top: 14px;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.guest-panel__bucket {
  padding: 12px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.8);
  color: var(--text-secondary);
  display: flex;
  justify-content: space-between;
  gap: 10px;
}

.guest-panel__bucket strong {
  color: var(--text-primary);
}

@media (max-width: 720px) {
  .guest-panel__buckets {
    grid-template-columns: 1fr;
  }
}
</style>
