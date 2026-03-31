<template>
  <el-dialog v-model="open" title="新建爬取任务" width="520px">
    <el-form label-position="top">
      <el-form-item label="目标豆瓣 URL">
        <el-input v-model="form.targetUrl" placeholder="https://movie.douban.com/subject/1292052/" />
      </el-form-item>
      <el-form-item label="期望抓取数量 (20-200)">
        <el-slider v-model="form.fetchCount" :min="20" :max="200" show-input />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="open = false">取消</el-button>
      <el-button type="primary" @click="submit">提交任务</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { reactive, watch } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, required: true }
});
const emit = defineEmits(["update:modelValue", "submit"]);

const form = reactive({
  targetUrl: "https://movie.douban.com/subject/1292052/",
  fetchCount: 120
});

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

function submit() {
  emit("submit", { ...form });
  open.value = false;
}
</script>
