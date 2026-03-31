<template>
  <section class="login-page">
    <div class="noise" />
    <article class="login-card">
      <p class="tag">电影口碑分析系统</p>
      <h1>欢迎回来</h1>
      <p class="sub">登录后开始管理电影采集与分析任务。</p>
      <el-form label-position="top">
        <el-form-item label="账号">
          <el-input placeholder="请输入账号" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input placeholder="请输入密码" type="password" show-password />
        </el-form-item>
      </el-form>
      <el-button type="primary" size="large" class="login-btn">立即登录</el-button>
    </article>
  </section>
</template>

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

.login-btn {
  width: 100%;
  margin-top: 6px;
}
</style>
