<template>
  <el-dialog v-model="open" title="扫码授权" width="460px" :close-on-click-modal="false">
    <div class="content">
      <el-skeleton v-if="loading" :rows="4" animated />
      <template v-else>
        <img v-if="qrcodeData" class="qrcode" :src="qrcodeData" alt="扫码二维码" />
        <el-empty v-else description="等待二维码..." />
      </template>
      <p class="status">{{ statusText }}</p>
      <el-tag :type="statusTagType" effect="dark">{{ statusPhase }}</el-tag>
    </div>
    <template #footer>
      <el-button @click="open = false">最小化</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, watch } from "vue";

const props = defineProps({
  modelValue: { type: Boolean, required: true },
  loading: { type: Boolean, default: false },
  qrcodeData: { type: String, default: "" },
  statusPhase: { type: String, default: "pending" },
  statusText: { type: String, default: "等待后端返回二维码..." }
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

const statusTagType = computed(() => {
  if (props.statusPhase === "AUTHORIZED") {
    return "success";
  }
  if (props.statusPhase === "FAILED" || props.statusPhase === "INVALID" || props.statusPhase === "EXPIRED") {
    return "danger";
  }
  return "warning";
});
</script>

<style scoped>
.content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}

.qrcode {
  width: 240px;
  height: 240px;
  object-fit: contain;
  border-radius: 12px;
  border: 1px solid #e5e7eb;
  padding: 10px;
  background: #fff;
}

.status {
  margin: 0;
  text-align: center;
  color: var(--text-secondary);
  line-height: 1.5;
}
</style>
