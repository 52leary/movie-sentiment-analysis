<template>
  <section class="login-page">
    <div class="noise" />
    <article class="login-card">
      <p class="tag">电影口碑分析系统</p>
      <h1>{{ activeTab.title }}</h1>
      <p class="sub">{{ activeTab.description }}</p>

      <nav class="role-tabs" aria-label="登录角色切换">
        <button
          v-for="tab in roleTabs"
          :key="tab.role"
          type="button"
          class="role-tab"
          :class="{ active: currentRole === tab.role }"
          @click="currentRole = tab.role"
        >
          <span>{{ tab.label }}</span>
          <small>{{ tab.hint }}</small>
        </button>
      </nav>

      <el-alert
        v-if="errorMessage"
        class="error-alert"
        :title="errorMessage"
        type="error"
        :closable="false"
        show-icon
      />

      <el-form label-position="top" @submit.prevent="handleSubmit">
        <el-form-item label="账号">
          <el-input v-model="formModel.username" placeholder="请输入账号" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="formModel.password" placeholder="请输入密码" type="password" show-password />
        </el-form-item>
        <button type="submit" class="native-submit" />
      </el-form>

      <div class="demo-credentials">
        <span>演示账号：</span>
        <strong>{{ activeTab.demo }}</strong>
      </div>

      <el-button :loading="submitting" type="primary" size="large" class="login-btn" @click="handleSubmit">
        {{ submitting ? "登录中..." : "立即登录" }}
      </el-button>
    </article>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { login } from "@/api/auth";
import { resolveHomePath, saveAuthSession } from "@/utils/auth";

const router = useRouter();
const route = useRoute();

const roleTabs = [
  {
    role: "admin",
    label: "管理员",
    hint: "后台管理",
    title: "管理员登录",
    description: "登录后进入后台管理端，处理电影采集、任务调度和可视化分析。",
    demo: "admin / password123"
  },
  {
    role: "user",
    label: "普通用户",
    hint: "报告查看",
    title: "用户登录",
    description: "登录后直接进入单页报告中心，查看电影口碑分析结果。",
    demo: "user / password123"
  }
];

const currentRole = ref("admin");
const submitting = ref(false);
const errorMessage = ref("");
const forms = reactive({
  admin: {
    username: "admin",
    password: "password123"
  },
  user: {
    username: "user",
    password: "password123"
  }
});

const activeTab = computed(() => roleTabs.find((tab) => tab.role === currentRole.value) || roleTabs[0]);
const formModel = computed(() => forms[currentRole.value]);

async function handleSubmit() {
  if (submitting.value) {
    return;
  }
  errorMessage.value = "";
  submitting.value = true;
  try {
    const session = await login({
      username: formModel.value.username,
      password: formModel.value.password,
      role: currentRole.value
    });
    saveAuthSession(session);

    const redirect = typeof route.query.redirect === "string" ? route.query.redirect : "";
    const targetPath = redirect.startsWith("/")
      ? redirect
      : resolveHomePath(session.user?.role);
    await router.replace(targetPath);
  } catch (error) {
    errorMessage.value = error?.response?.data?.message || "登录失败，请稍后重试。";
  } finally {
    submitting.value = false;
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 20px;
  background: radial-gradient(circle at 20% 20%, #89aeff 0, transparent 30%),
    radial-gradient(circle at 82% 10%, #93eac4 0, transparent 28%),
    linear-gradient(135deg, #e8f0ff 0%, #f6f9ff 45%, #eef4ff 100%);
  position: relative;
  overflow: hidden;
}

.noise {
  position: absolute;
  inset: 0;
  background-image: linear-gradient(rgba(255, 255, 255, 0.16) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.16) 1px, transparent 1px);
  background-size: 42px 42px;
  opacity: 0.3;
}

.login-card {
  width: min(480px, 100%);
  padding: 30px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 20px 50px rgba(70, 110, 190, 0.18);
  backdrop-filter: blur(10px);
  z-index: 1;
}

.tag {
  margin: 0 0 8px;
  color: var(--primary-blue);
  font-weight: 600;
}

h1 {
  margin: 0;
  font-size: 30px;
}

.sub {
  margin: 10px 0 20px;
  color: var(--text-secondary);
}

.role-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 18px;
}

.role-tab {
  border: none;
  border-radius: 14px;
  padding: 14px 16px;
  background: rgba(235, 241, 255, 0.72);
  color: var(--text-primary);
  text-align: left;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease, background-color 0.2s ease;
}

.role-tab span,
.role-tab small {
  display: block;
}

.role-tab span {
  font-size: 15px;
  font-weight: 700;
}

.role-tab small {
  margin-top: 4px;
  color: var(--text-secondary);
}

.role-tab.active {
  background: linear-gradient(135deg, rgba(68, 128, 247, 0.18), rgba(68, 128, 247, 0.08));
  box-shadow: inset 0 0 0 1px rgba(68, 128, 247, 0.2), 0 10px 24px rgba(68, 128, 247, 0.12);
  transform: translateY(-1px);
}

.error-alert {
  margin-bottom: 16px;
}

.native-submit {
  display: none;
}

.demo-credentials {
  margin-top: 14px;
  color: var(--text-secondary);
  font-size: 13px;
}

.demo-credentials strong {
  color: var(--text-primary);
}

.login-btn {
  width: 100%;
  margin-top: 14px;
}

@media (max-width: 640px) {
  .login-card {
    padding: 24px;
  }

  .role-tabs {
    grid-template-columns: 1fr;
  }
}
</style>
