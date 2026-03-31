<template>
  <el-drawer v-model="open" title="电影评论明细" size="40%">
    <div class="reviews">
      <article v-for="item in reviews" :key="item.id" class="review-card">
        <header>
          <strong>{{ item.author }}</strong>
          <span>{{ item.publishTime }}</span>
        </header>
        <p>{{ item.content }}</p>
      </article>
    </div>
  </el-drawer>
</template>

<script setup>
import { watch } from "vue";

import { reviews } from "@/mock/api";

const props = defineProps({
  modelValue: { type: Boolean, required: true }
});
const emit = defineEmits(["update:modelValue"]);
const open = defineModel({ type: Boolean, default: false });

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
