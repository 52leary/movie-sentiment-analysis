<template>
  <el-dialog v-model="open" title="免登录爬取" width="560px">
    <div class="strategy-card">
      <p class="strategy-card__eyebrow">固定抓取策略</p>
      <strong class="strategy-card__title">免登录代理固定样本</strong>
      <div class="strategy-card__grid">
        <span>好评 / 一般 / 差评</span>
        <span>各 5 页</span>
        <span>每页 20 条</span>
        <span>合计 300 条</span>
      </div>
    </div>
    <el-form label-position="top">
      <el-form-item label="目标豆瓣 URL">
        <el-input v-model="form.targetUrl" placeholder="https://movie.douban.com/subject/1292052/" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="open = false">取消</el-button>
      <el-button class="guest-submit" type="primary" @click="submit">开始免登录抓取</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { reactive, watch } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, required: true }
});
const emit = defineEmits(["update:modelValue", "submit"]);

const open = defineModel({ type: Boolean, default: false });
const form = reactive({
  targetUrl: "https://movie.douban.com/subject/1292052/"
});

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

function submit() {
  emit("submit", { targetUrl: form.targetUrl });
  open.value = false;
}
</script>

<style scoped>
.strategy-card {
  margin-bottom: 18px;
  padding: 18px;
  border-radius: 18px;
  background:
    radial-gradient(circle at top right, rgba(23, 176, 171, 0.16), transparent 36%),
    linear-gradient(180deg, #f6fffe, #eef9f8);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8);
}

.strategy-card__eyebrow {
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--text-secondary);
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.strategy-card__title {
  display: block;
  color: var(--text-primary);
  font-size: 18px;
}

.strategy-card__grid {
  margin-top: 12px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  color: var(--text-secondary);
  font-size: 13px;
}

.guest-submit {
  border: none;
  background: linear-gradient(145deg, #17b0ab, #118f98);
}
</style>
