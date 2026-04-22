<template>
  <section class="user-home">
    <div class="hero">
      <p class="eyebrow">用户端</p>
      <h1>电影口碑洞察中心</h1>
      <p class="summary">这里直接复用管理员端的分析报告能力，登录后即可按电影查看情感分布、词云和代表性评论。</p>
    </div>

    <ReportWorkspace :show-title="false" />
  </section>
</template>

<script setup>
import ReportWorkspace from "@/components/reports/ReportWorkspace.vue";
</script>

<style scoped>
.user-home {
  padding-bottom: 24px;
}

.hero {
  margin: 4px 0 20px;
  padding: 28px;
  border-radius: 22px;
  background:
    linear-gradient(135deg, rgba(68, 128, 247, 0.16), rgba(255, 255, 255, 0.9)),
    var(--surface);
  box-shadow: var(--card-shadow);
}

.eyebrow {
  margin: 0;
  color: var(--primary-blue);
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

h1 {
  margin: 10px 0 12px;
  font-size: 30px;
}

.summary {
  margin: 0;
  max-width: 720px;
  color: var(--text-secondary);
  line-height: 1.7;
}

@media (max-width: 900px) {
  .hero {
    padding: 22px;
  }

  h1 {
    font-size: 26px;
  }
}
</style>
