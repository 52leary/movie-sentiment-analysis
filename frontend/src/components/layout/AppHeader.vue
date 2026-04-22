<template>
  <header class="topbar">
    <h2>
      {{ greeting.prefix }} <span>{{ greeting.accent }}</span>{{ greeting.suffix }}
    </h2>
    <div class="actions">
      <button class="notice-btn">
        <el-icon><Bell /></el-icon>
        <i class="dot" />
      </button>
      <el-dropdown @command="handleCommand">
        <span class="avatar">{{ avatarText }}</span>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item disabled>{{ currentUser.display_name || currentUser.username }}</el-dropdown-item>
            <el-dropdown-item command="logout">退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </header>
</template>

<script setup>
import { computed } from "vue";
import { useRouter } from "vue-router";

import { logout } from "@/api/auth";
import { clearAuthSession, getAvatarText, readAuthSession } from "@/utils/auth";

const router = useRouter();

const currentUser = computed(
  () =>
    readAuthSession()?.user || {
      username: "admin",
      display_name: "管理员",
      role: "admin"
    }
);

const avatarText = computed(() => getAvatarText(currentUser.value));

const greeting = computed(() => {
  const accent = currentUser.value.role === "user" ? "user" : "admin";
  return {
    prefix: "Hello",
    accent,
    suffix: ", welcome back!"
  };
});

async function handleCommand(command) {
  if (command !== "logout") {
    return;
  }
  try {
    await logout();
  } catch {
    // Logout is stateless in the current demo flow; local cleanup is enough.
  }
  clearAuthSession();
  await router.push("/login");
}
</script>

<style scoped>
.topbar {
  height: 68px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
}

h2 {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  display: flex;
  align-items: center;
  gap: 8px;
}

h2 span {
  color: var(--primary-blue);
  text-transform: lowercase;
}

.actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.notice-btn {
  width: 42px;
  height: 42px;
  border: none;
  border-radius: 12px;
  background: #fff;
  box-shadow: var(--card-shadow);
  position: relative;
  cursor: pointer;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 99px;
  background: #ff3b30;
  position: absolute;
  top: 11px;
  right: 11px;
}

.avatar {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  color: #fff;
  background: linear-gradient(135deg, #84a9ff, #4480f7);
  font-weight: 700;
  cursor: pointer;
}

@media (max-width: 900px) {
  .topbar {
    padding: 0 16px;
  }

  h2 {
    font-size: 18px;
    gap: 6px;
  }
}
</style>
