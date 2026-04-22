<template>
  <article class="task-panel" :class="[`task-panel--${tone}`, { 'task-panel--compact': compact }]">
    <div class="task-panel__head">
      <div class="task-panel__title-group">
        <p class="task-panel__eyebrow">{{ title }}</p>
        <strong class="task-panel__title">{{ subtitle || task.statusText }}</strong>
      </div>
      <div class="task-panel__badges">
        <span class="task-panel__badge">{{ phaseLabel }}</span>
        <span v-if="transportLabel" class="task-panel__badge task-panel__badge--ghost">{{ transportLabel }}</span>
      </div>
    </div>
    <p class="task-panel__status">{{ task.statusText }}</p>
    <p v-if="detailText" class="task-panel__detail">{{ detailText }}</p>
    <div class="task-panel__meter">
      <span class="task-panel__meter-fill" :style="meterStyle" />
    </div>
    <div class="task-panel__meta">
      <span>{{ task.insertedCount }} / {{ task.targetCount || "-" }}</span>
      <span v-if="task.failedCount > 0">失败页 {{ task.failedCount }}</span>
      <span v-if="task.resumed">续爬</span>
      <span v-if="task.recoveryMode">恢复模式</span>
      <span v-if="updatedAt">更新于 {{ updatedAt }}</span>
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
  title: { type: String, default: "当前爬取任务" },
  subtitle: { type: String, default: "" },
  compact: { type: Boolean, default: false },
  transportLabel: { type: String, default: "" }
});

const tone = computed(() => getSpiderTaskTone(props.task));
const phaseLabel = computed(() => getSpiderTaskPhaseLabel(props.task));
const updatedAt = computed(() => formatSpiderTaskTime(props.task?.updatedAt));
const detailText = computed(() => {
  const message = String(props.task?.message || "").trim();
  if (!message || message === props.task?.statusText) {
    return "";
  }
  return message;
});
const meterStyle = computed(() => ({
  width: `${Math.max(0, Math.min(100, Number(props.task?.progressPercent || 0)))}%`
}));
</script>

<style scoped>
.task-panel {
  border-radius: 18px;
  padding: 16px 18px;
  border: 1px solid rgba(79, 137, 248, 0.14);
  background:
    radial-gradient(circle at top right, rgba(79, 137, 248, 0.12), transparent 34%),
    linear-gradient(180deg, #fdfefe, #f6f9ff);
  box-shadow: 0 10px 24px rgba(31, 41, 55, 0.06);
}

.task-panel--compact {
  padding: 14px 16px;
}

.task-panel--pending {
  border-color: rgba(247, 176, 67, 0.24);
  background:
    radial-gradient(circle at top right, rgba(247, 176, 67, 0.16), transparent 34%),
    linear-gradient(180deg, #fffdf7, #fff7ea);
}

.task-panel--running {
  border-color: rgba(79, 137, 248, 0.2);
}

.task-panel--finished {
  border-color: rgba(32, 201, 151, 0.22);
  background:
    radial-gradient(circle at top right, rgba(32, 201, 151, 0.14), transparent 34%),
    linear-gradient(180deg, #fbfffd, #eefcf7);
}

.task-panel--failed {
  border-color: rgba(214, 69, 93, 0.2);
  background:
    radial-gradient(circle at top right, rgba(214, 69, 93, 0.12), transparent 34%),
    linear-gradient(180deg, #fffdfd, #fff3f5);
}

.task-panel__head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.task-panel__title-group {
  min-width: 0;
}

.task-panel__eyebrow {
  margin: 0 0 6px;
  font-size: 12px;
  color: var(--text-secondary);
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.task-panel__title {
  display: block;
  color: var(--text-primary);
  font-size: 18px;
  line-height: 1.35;
}

.task-panel--compact .task-panel__title {
  font-size: 16px;
}

.task-panel__badges {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.task-panel__badge {
  display: inline-flex;
  align-items: center;
  height: fit-content;
  padding: 6px 10px;
  border-radius: 999px;
  background: rgba(63, 118, 235, 0.12);
  color: #2f63cc;
  font-size: 12px;
  font-weight: 700;
}

.task-panel__badge--ghost {
  background: rgba(31, 41, 55, 0.06);
  color: var(--text-secondary);
}

.task-panel__status {
  margin: 12px 0 6px;
  color: var(--text-primary);
  font-weight: 600;
}

.task-panel__detail {
  margin: 0 0 12px;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.6;
}

.task-panel__meter {
  overflow: hidden;
  height: 12px;
  border-radius: 999px;
  background: rgba(31, 41, 55, 0.08);
}

.task-panel__meter-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #5aa2ff, #3f76eb);
  transition: width 0.28s ease;
}

.task-panel--pending .task-panel__meter-fill {
  background: linear-gradient(90deg, #f7b043, #ef8e17);
}

.task-panel--finished .task-panel__meter-fill {
  background: linear-gradient(90deg, #35d7a4, #1fb584);
}

.task-panel--failed .task-panel__meter-fill {
  background: linear-gradient(90deg, #f27a8d, #d6455d);
}

.task-panel__meta {
  margin-top: 12px;
  display: flex;
  gap: 10px 14px;
  flex-wrap: wrap;
  color: var(--text-secondary);
  font-size: 13px;
}

@media (max-width: 680px) {
  .task-panel {
    padding: 14px;
  }

  .task-panel__head {
    flex-direction: column;
  }
}
</style>
