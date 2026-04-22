import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/movies", () => ({
  fetchMovies: vi.fn()
}));

vi.mock("@/api/reports", () => ({
  fetchReportOverview: vi.fn()
}));

vi.mock("@/api/nlp", () => ({
  fetchNlpMovieResults: vi.fn()
}));

vi.mock("@/components/reports/ReportHeroCard.vue", () => ({
  default: {
    name: "ReportHeroCard",
    props: ["movie"],
    template: "<div class='hero-stub'>{{ movie?.title }}</div>"
  }
}));

vi.mock("@/components/reports/ReportSummaryCards.vue", () => ({
  default: {
    name: "ReportSummaryCards",
    props: ["summary"],
    template: "<div class='summary-stub'>{{ summary?.done_reviews }}</div>"
  }
}));

vi.mock("@/components/reports/SentimentChart.vue", () => ({
  default: {
    name: "SentimentChart",
    props: ["distribution"],
    template: "<div class='sentiment-stub'>{{ distribution?.positive?.count || 0 }}</div>"
  }
}));

vi.mock("@/components/reports/WordcloudPanel.vue", () => ({
  default: {
    name: "WordcloudPanel",
    props: ["words"],
    template: "<div class='wordcloud-stub'>{{ words?.length || 0 }}</div>"
  }
}));

vi.mock("@/components/reports/RepresentativeReviews.vue", () => ({
  default: {
    name: "RepresentativeReviews",
    props: ["reviews"],
    template: "<div class='reviews-stub'>{{ reviews?.positive?.author || 'none' }}</div>"
  }
}));

import { fetchMovies } from "@/api/movies";
import { fetchNlpMovieResults } from "@/api/nlp";
import { fetchReportOverview } from "@/api/reports";
import ReportsView from "@/views/ReportsView.vue";

const stubs = {
  "el-select": {
    template: "<div><slot /></div>"
  },
  "el-option": {
    template: "<div><slot /></div>"
  },
  "el-button": {
    template: "<button @click=\"$emit('click')\"><slot /></button>"
  },
  "el-empty": {
    props: ["description"],
    template: "<div>{{ description }}</div>"
  },
  "el-alert": {
    props: ["title"],
    template: "<div>{{ title }}</div>"
  },
  "el-skeleton": {
    template: "<div>正在加载报告数据...</div>"
  },
  NlpResultsDrawer: {
    template: "<div class='drawer-stub' />"
  }
};

describe("reports view", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows loading state while fetching movies", async () => {
    let resolveMovies;
    fetchMovies.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveMovies = resolve;
      })
    );

    const wrapper = mount(ReportsView, { global: { stubs } });
    expect(wrapper.text()).toContain("正在加载报告数据");

    resolveMovies({ total: 0, items: [] });
    await flushPromises();
    wrapper.unmount();
  });

  it("shows empty state when movie list is empty", async () => {
    fetchMovies.mockResolvedValueOnce({ total: 0, items: [] });

    const wrapper = mount(ReportsView, { global: { stubs } });
    await flushPromises();

    expect(wrapper.text()).toContain("暂无可分析电影");
    wrapper.unmount();
  });

  it("shows error state when overview loading fails", async () => {
    fetchMovies.mockResolvedValueOnce({
      total: 1,
      items: [{ id: 1, title: "测试电影" }]
    });
    fetchReportOverview.mockRejectedValueOnce(new Error("network"));

    const wrapper = mount(ReportsView, { global: { stubs } });
    await flushPromises();

    expect(fetchReportOverview).toHaveBeenCalledWith(1);
    expect(wrapper.text()).toContain("加载分析报告失败");
    wrapper.unmount();
  });

  it("renders report cards when overview data is ready", async () => {
    fetchMovies.mockResolvedValueOnce({
      total: 1,
      items: [{ id: 1, title: "测试电影" }]
    });
    fetchReportOverview.mockResolvedValueOnce({
      movie: { movie_id: 1, title: "测试电影" },
      summary: { done_reviews: 8 },
      sentiment_distribution: { positive: { count: 6 }, negative: { count: 2 } },
      wordcloud: [{ name: "演技", value: 3 }],
      representative_reviews: {
        positive: { author: "用户A" },
        negative: { author: "用户B" }
      }
    });

    const wrapper = mount(ReportsView, { global: { stubs } });
    await flushPromises();

    expect(wrapper.find(".hero-stub").text()).toContain("测试电影");
    expect(wrapper.find(".summary-stub").text()).toContain("8");
    expect(wrapper.find(".sentiment-stub").text()).toContain("6");
    expect(wrapper.find(".wordcloud-stub").text()).toContain("1");
    expect(wrapper.find(".reviews-stub").text()).toContain("用户A");
    wrapper.unmount();
  });

  it("opens review drawer and loads nlp results", async () => {
    fetchMovies.mockResolvedValueOnce({
      total: 1,
      items: [{ id: 1, title: "测试电影" }]
    });
    fetchReportOverview.mockResolvedValueOnce({
      movie: { movie_id: 1, title: "测试电影" },
      summary: { done_reviews: 8, current_job_status: "SUCCESS" },
      sentiment_distribution: { positive: { count: 6 }, negative: { count: 2 } },
      wordcloud: [{ name: "演技", value: 3 }],
      representative_reviews: {
        positive: { author: "用户A" },
        negative: { author: "用户B" }
      }
    });
    fetchNlpMovieResults.mockResolvedValueOnce({
      movie: { movie_id: 1, title: "测试电影" },
      summary: { done_reviews: 8, current_job_status: "SUCCESS" },
      reviews: [],
      pagination: { page: 1, page_size: 10, total: 0 }
    });

    const wrapper = mount(ReportsView, { global: { stubs } });
    await flushPromises();

    await wrapper.find(".view-results-btn").trigger("click");
    await flushPromises();

    expect(fetchNlpMovieResults).toHaveBeenCalledWith(1, {
      page: 1,
      pageSize: 10,
      polarity: "",
      status: "",
      sortBy: "nlp_score",
      sortOrder: "desc",
      scoreMin: null,
      scoreMax: null
    });
    wrapper.unmount();
  });
});
