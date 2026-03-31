<template>
  <header class="topbar">
    <h2>
      Hello <span>admin</span>, welcome back!
    </h2>
    <div class="actions">
      <button class="notice-btn">
        <el-icon><Bell /></el-icon>
        <i class="dot" />
      </button>
      <el-dropdown>
        <span class="avatar">A</span>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item>个人设置</el-dropdown-item>
            <el-dropdown-item>退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </header>
</template>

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
}

h2 span {
  color: var(--primary-blue);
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
  }
}
</style>
