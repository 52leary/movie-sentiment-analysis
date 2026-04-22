<template>
  <section class="review-grid">
    <article class="panel review-card review-card--positive">
      <header>
        <h3>正向代表评论</h3>
        <span class="sentiment-tag sentiment-tag--positive">POSITIVE</span>
      </header>
      <template v-if="reviews?.positive">
        <p class="meta">
          <span>作者：{{ reviews.positive.author || "匿名用户" }}</span>
          <span>星级：{{ reviews.positive.rating_stars ?? "-" }}</span>
          <span>有用 {{ reviews.positive.useful_count ?? 0 }}</span>
        </p>
        <p class="meta">
          <span>基础分：{{ formatScore(reviews.positive.nlp_score) }}</span>
          <span>综合分：{{ formatScore(reviews.positive.weighted_sentiment_score) }}</span>
          <span>置信度：{{ formatScore(reviews.positive.nlp_confidence) }}</span>
          <span>权重：{{ formatNumber(reviews.positive.helpfulness_weight) }}</span>
        </p>
        <p class="content">{{ reviews.positive.content || "-" }}</p>
      </template>
      <p v-else class="placeholder">暂无正向代表评论。</p>
    </article>

    <article class="panel review-card review-card--negative">
      <header>
        <h3>负向代表评论</h3>
        <span class="sentiment-tag sentiment-tag--negative">NEGATIVE</span>
      </header>
      <template v-if="reviews?.negative">
        <p class="meta">
          <span>作者：{{ reviews.negative.author || "匿名用户" }}</span>
          <span>星级：{{ reviews.negative.rating_stars ?? "-" }}</span>
          <span>有用 {{ reviews.negative.useful_count ?? 0 }}</span>
        </p>
        <p class="meta">
          <span>基础分：{{ formatScore(reviews.negative.nlp_score) }}</span>
          <span>综合分：{{ formatScore(reviews.negative.weighted_sentiment_score) }}</span>
          <span>置信度：{{ formatScore(reviews.negative.nlp_confidence) }}</span>
          <span>权重：{{ formatNumber(reviews.negative.helpfulness_weight) }}</span>
        </p>
        <p class="content">{{ reviews.negative.content || "-" }}</p>
      </template>
      <p v-else class="placeholder">暂无负向代表评论。</p>
    </article>
  </section>
</template>

<script setup>
defineProps({
  reviews: {
    type: Object,
    default: () => ({ positive: null, negative: null })
  }
});

function formatScore(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function formatNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return Number(value).toFixed(2);
}
</script>

<style scoped>
.review-grid {
  margin-top: 16px;
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.review-card {
  padding: 18px;
}

header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

h3 {
  margin: 0;
  font-size: 18px;
}

.sentiment-tag {
  font-size: 12px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
}

.sentiment-tag--positive {
  color: #0f6f4f;
  background: rgba(32, 201, 151, 0.18);
}

.sentiment-tag--negative {
  color: #9f1239;
  background: rgba(239, 68, 68, 0.16);
}

.meta {
  margin: 12px 0 0;
  color: var(--text-secondary);
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}

.content {
  margin: 14px 0 0;
  line-height: 1.75;
  color: #26323f;
  white-space: pre-wrap;
  word-break: break-word;
}

.placeholder {
  margin: 18px 0 0;
  color: var(--text-secondary);
}

.review-card--positive {
  border: 1px solid rgba(32, 201, 151, 0.24);
}

.review-card--negative {
  border: 1px solid rgba(239, 68, 68, 0.24);
}

@media (max-width: 980px) {
  .review-grid {
    grid-template-columns: 1fr;
  }
}
</style>
