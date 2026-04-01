<template>
  <el-drawer v-model="open" title="电影评论明细" size="40%">
    <div class="toolbar">
      <span class="toolbar-label">从最新第</span>
      <el-input-number v-model="startIndex" :min="1" :max="9999999" />
      <span class="toolbar-label">条开始</span>
      <el-button class="apply-btn" @click="applyStart">应用</el-button>
    </div>
    <el-skeleton v-if="loading" :rows="5" animated />
    <div class="reviews">
      <article v-for="item in reviews" :key="item.id" class="review-card">
        <header>
          <strong>{{ item.author }}</strong>
          <span>{{ item.publishTime }}</span>
        </header>
        <p>{{ item.content }}</p>
      </article>
      <el-empty v-if="!loading && reviews.length === 0" description="暂无评论数据" />
    </div>
  </el-drawer>
</template>

<script setup>
import { computed, ref, watch } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, required: true },
  reviews: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  startFromLatest: { type: Number, default: 1 }
});
const emit = defineEmits(["update:modelValue", "apply-start-from-latest"]);
const open = defineModel({ type: Boolean, default: false });
const reviews = computed(() => props.reviews);
const loading = computed(() => props.loading);
const startIndex = ref(props.startFromLatest);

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

watch(
  () => props.startFromLatest,
  (value) => {
    startIndex.value = value;
  },
  { immediate: true }
);

function applyStart() {
  emit("apply-start-from-latest", startIndex.value);
}
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
  padding: 10px 12px;
  border-radius: 12px;
  background: #f6f8fc;
}

.toolbar-label {
  color: #4b5565;
  font-weight: 600;
}

.apply-btn {
  margin: 0;
  border-radius: 10px;
  font-weight: 700;
  color: #fff;
  border: 1px solid transparent;
  background: linear-gradient(145deg, #4f89f8, #3f76eb);
  box-shadow: 0 8px 16px rgba(65, 120, 235, 0.22);
}

.reviews {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.review-card {
  background: var(--soft-grey);
  border-radius: 12px;
  padding: 12px;
  border: 1px solid #edf1f8;
}

header {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
}

span {
  color: var(--text-secondary);
  font-size: 12px;
}

p {
  margin: 0;
  line-height: 1.6;
}
</style>
