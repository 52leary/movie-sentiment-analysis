<template>
  <el-drawer v-model="open" title="电影评论明细" size="40%">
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
import { computed, watch } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, required: true },
  reviews: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false }
});
const emit = defineEmits(["update:modelValue"]);
const open = defineModel({ type: Boolean, default: false });
const reviews = computed(() => props.reviews);
const loading = computed(() => props.loading);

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
</script>

<style scoped>
.reviews {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.review-card {
  background: var(--soft-grey);
  border-radius: 12px;
  padding: 12px;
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
