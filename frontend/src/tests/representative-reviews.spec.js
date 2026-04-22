import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import RepresentativeReviews from "@/components/reports/RepresentativeReviews.vue";

describe("representative reviews", () => {
  it("renders useful count and weighted score", () => {
    const wrapper = mount(RepresentativeReviews, {
      props: {
        reviews: {
          positive: {
            author: "用户A",
            rating_stars: 5,
            useful_count: 18,
            nlp_score: 0.92,
            weighted_sentiment_score: 0.84,
            nlp_confidence: 0.95,
            helpfulness_weight: 3.94,
            content: "正向评论"
          },
          negative: {
            author: "用户B",
            rating_stars: 1,
            useful_count: 9,
            nlp_score: 0.12,
            weighted_sentiment_score: 0.18,
            nlp_confidence: 0.9,
            helpfulness_weight: 3.3,
            content: "负向评论"
          }
        }
      }
    });

    expect(wrapper.text()).toContain("有用 18");
    expect(wrapper.text()).toContain("综合分：84.0%");
    expect(wrapper.text()).toContain("有用 9");
    expect(wrapper.text()).toContain("权重：3.30");
  });
});
