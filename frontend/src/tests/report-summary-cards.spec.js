import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import ReportSummaryCards from "@/components/reports/ReportSummaryCards.vue";

describe("report summary cards", () => {
  it("shows overall composite score instead of the old average metrics", () => {
    const wrapper = mount(ReportSummaryCards, {
      props: {
        summary: {
          total_reviews: 12,
          done_reviews: 8,
          positive_reviews: 5,
          negative_reviews: 3,
          average_score: 0.61,
          weighted_average_score: 0.58,
          overall_composite_score: 0.55,
          last_analyzed_at: "2026-04-06T10:00:00"
        }
      }
    });

    expect(wrapper.text()).toContain("总综合分数");
    expect(wrapper.text()).toContain("55.0%");
    expect(wrapper.text()).not.toContain("平均口碑倾向分");
    expect(wrapper.text()).not.toContain("帮助度加权口碑分");
  });
});
