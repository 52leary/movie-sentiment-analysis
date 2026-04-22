<template>
  <el-dialog v-model="open" :title="dialogTitle" width="520px">
    <el-form label-position="top">
      <template v-if="isCreateMode">
        <el-form-item label="目标豆瓣 URL">
          <el-input v-model="form.targetUrl" placeholder="https://movie.douban.com/subject/1292052/" />
        </el-form-item>
      </template>
      <template v-else>
        <div class="append-summary">
          <p class="append-summary__label">目标电影</p>
          <strong class="append-summary__title">{{ movieTitle }}</strong>
          <span class="append-summary__meta">豆瓣 ID: {{ props.movie?.doubanId || "-" }}</span>
        </div>
      </template>
      <el-form-item :label="countLabel">
        <el-slider v-model="form.fetchCount" :min="20" :max="1000" show-input />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="open = false">取消</el-button>
      <el-button type="primary" @click="submit">{{ submitLabel }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, watch } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, required: true },
  mode: { type: String, default: "create" },
  movie: { type: Object, default: null }
});
const emit = defineEmits(["update:modelValue", "submit"]);

const form = reactive({
  targetUrl: "https://movie.douban.com/subject/1292052/",
  fetchCount: 120
});

const open = defineModel({ type: Boolean, default: false });
const isCreateMode = computed(() => props.mode !== "append");
const dialogTitle = computed(() => (isCreateMode.value ? "新建爬取任务" : "追加爬取"));
const countLabel = computed(() => (isCreateMode.value ? "期望抓取数量 (20-1000)" : "追加抓取数量 (20-1000)"));
const submitLabel = computed(() => (isCreateMode.value ? "提交任务" : "开始追加"));
const movieTitle = computed(() => {
  const title = String(props.movie?.title || "").trim();
  if (title) {
    return title;
  }
  const doubanId = String(props.movie?.doubanId || "").trim();
  return doubanId ? `豆瓣电影 ${doubanId}` : "未选择电影";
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

watch(
  () => props.mode,
  (value) => {
    if (value === "append" && form.fetchCount < 20) {
      form.fetchCount = 20;
    }
  },
  { immediate: true }
);

function submit() {
  emit("submit", {
    mode: props.mode,
    movieId: props.movie?.id ?? null,
    targetUrl: isCreateMode.value ? form.targetUrl : "",
    fetchCount: form.fetchCount
  });
  open.value = false;
}
</script>

<style scoped>
.append-summary {
  margin-bottom: 18px;
  padding: 16px 18px;
  border-radius: 16px;
  background: linear-gradient(180deg, #f9fbff, #f2f6ff);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.75);
}

.append-summary__label {
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--text-secondary);
}

.append-summary__title {
  display: block;
  font-size: 18px;
  color: var(--text-primary);
}

.append-summary__meta {
  display: inline-block;
  margin-top: 6px;
  color: var(--text-secondary);
  font-size: 13px;
}
</style>
