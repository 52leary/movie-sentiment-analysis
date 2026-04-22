import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import NlpResultsDrawer from "@/components/nlp/NlpResultsDrawer.vue";

const stubs = {
  "el-drawer": {
    props: ["modelValue"],
    template: "<div><slot name='header' /><slot /></div>"
  },
  "el-select": {
    template: "<div><slot /></div>"
  },
  "el-option": {
    template: "<div><slot /></div>"
  },
  "el-tag": {
    template: "<span><slot /></span>"
  },
  "el-pagination": {
    template: "<div />"
  }
};

describe("nlp results drawer", () => {
  it("shows useful count and weighted score for reviews", () => {
    const wrapper = mount(NlpResultsDrawer, {
      props: {
        modelValue: true,
        result: {
          movie: { movie_id: 1, title: "测试电影" },
          summary: {
            total_reviews: 2,
            done_reviews: 2,
            processing_reviews: 0,
            pending_reviews: 0,
            failed_reviews: 0,
            positive_reviews: 1,
            negative_reviews: 1,
            average_score: 0.58,
            weighted_average_score: 0.44,
            overall_composite_score: 0.44,
            last_analyzed_at: "2026-04-05T10:00:00",
            current_job_status: "SUCCESS"
          },
          reviews: [
            {
              id: 1,
              author: "用户A",
              rating_stars: 5,
              content: "很有帮助的评论",
              useful_count: 12,
              helpfulness_weight: 3.56,
              weighted_sentiment_score: 0.87,
              nlp_status: "DONE",
              nlp_polarity: "POSITIVE",
              nlp_score: 0.91,
              nlp_confidence: 0.95,
              nlp_keywords: ["演技"],
              nlp_analyzed_at: "2026-04-05T10:00:00",
              nlp_error_message: null
            }
          ],
          pagination: { page: 1, page_size: 10, total: 1 }
        }
      },
      global: { stubs }
    });

    expect(wrapper.text()).toContain("总综合分数");
    expect(wrapper.text()).toContain("44.0%");
    expect(wrapper.text()).not.toContain("处理中");
    expect(wrapper.text()).not.toContain("待分析");
    expect(wrapper.text()).not.toContain("失败");
    expect(wrapper.text()).not.toContain("平均口碑倾向分");
    expect(wrapper.text()).not.toContain("帮助度加权口碑分");
    expect(wrapper.text()).toContain("帮助度综合分 87.0%");
    expect(wrapper.text()).toContain("有用 12");
    expect(wrapper.text()).toContain("权重 3.56");
    expect(wrapper.text()).not.toContain("模型 transformer:v1");
    expect(wrapper.text()).not.toContain("规则");
  });
});
