<template>
  <section>
    <h1 class="page-title">NLP 调度中心</h1>
    <article class="panel nlp-shell">
      <div class="row">
        <article class="stat-item">
          <p>待分析文本</p>
          <strong>7,210</strong>
        </article>
        <article class="stat-item">
          <p>已分析文本</p>
          <strong>38,000</strong>
        </article>
        <article class="stat-item">
          <p>Worker 状态</p>
          <strong>idle</strong>
        </article>
      </div>
      <section class="controls">
        <el-progress :percentage="72" color="#20C997" :stroke-width="14" />
        <div class="btns">
          <el-button type="primary" size="large">启动 Celery 分析</el-button>
          <el-button size="large">定制领域词典</el-button>
        </div>
      </section>
    </article>
  </section>
</template>

<style scoped>
.nlp-shell {
  margin-top: 16px;
  padding: 20px;
}

.row {
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.stat-item {
  background: var(--soft-grey);
  border-radius: 12px;
  padding: 14px;
}

p {
  margin: 0;
  color: var(--text-secondary);
}

strong {
  display: block;
  margin-top: 8px;
  font-size: 30px;
}

.controls {
  margin-top: 20px;
}

.btns {
  margin-top: 16px;
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

@media (max-width: 900px) {
  .row {
    grid-template-columns: 1fr;
  }
}
</style>
