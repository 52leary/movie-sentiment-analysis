<template>
  <aside class="sidebar panel">
    <div class="brand">
      <div class="logo">M</div>
      <div class="brand-text">
        <strong>MoviePulse</strong>
        <span>口碑分析后台</span>
      </div>
    </div>
    <el-menu :default-active="activePath" router class="menu">
      <el-menu-item index="/dashboard">
        <el-icon><DataLine /></el-icon>
        <span>Dashboard</span>
      </el-menu-item>
      <el-menu-item index="/movies">
        <el-icon><Film /></el-icon>
        <span>Movies</span>
      </el-menu-item>
      <el-menu-item index="/nlp">
        <el-icon><MagicStick /></el-icon>
        <span>NLP</span>
      </el-menu-item>
      <el-menu-item index="/reports">
        <el-icon><PieChart /></el-icon>
        <span>Reports</span>
      </el-menu-item>
    </el-menu>
  </aside>
</template>

<script setup>
import { computed } from "vue";
import { useRoute } from "vue-router";

const route = useRoute();
const activePath = computed(() => route.path);
</script>

<style scoped>
.sidebar {
  margin: 20px;
  border-radius: var(--card-radius);
  padding: 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 6px 10px;
}

.logo {
  width: 38px;
  height: 38px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  color: #fff;
  background: linear-gradient(140deg, #4480f7, #5f96ff);
  font-weight: 700;
}

.brand-text strong {
  display: block;
  font-size: 15px;
}

.brand-text span {
  font-size: 12px;
  color: var(--text-secondary);
}

.menu {
  background: transparent;
}

:deep(.el-menu-item) {
  margin-bottom: 8px;
  border-radius: var(--menu-radius);
  color: #425466;
}

:deep(.el-menu-item.is-active) {
  background: #f0f5ff;
  color: var(--primary-blue);
  font-weight: 600;
}

@media (max-width: 900px) {
  .brand-text,
  :deep(.el-menu-item > span) {
    display: none;
  }

  .sidebar {
    margin: 12px;
    padding: 14px 8px;
  }
}
</style>
