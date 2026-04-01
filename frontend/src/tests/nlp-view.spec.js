import { flushPromises, shallowMount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/nlp", () => ({
  fetchNlpMovieProgress: vi.fn(),
  startMovieAnalysis: vi.fn()
}));

vi.mock("element-plus", () => ({
  ElMessage: {
    success: vi.fn(),
    error: vi.fn()
  }
}));

import { fetchNlpMovieProgress, startMovieAnalysis } from "@/api/nlp";
import NlpView from "@/views/NlpView.vue";

const stubs = {
  "el-button": { template: "<button @click=\"$emit('click')\"><slot /></button>" },
  "el-progress": { template: "<div><slot /></div>" },
  "el-tag": { template: "<span><slot /></span>" },
  NlpMovieProgressCard: {
    props: ["item", "busyMovieId"],
    template:
      "<button class='start-btn' @click=\"$emit('start', item.movie_id)\">{{ item.title }}</button>"
  }
};

describe("nlp view", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("loads grouped movie progress on mount", async () => {
    fetchNlpMovieProgress.mockResolvedValueOnce({
      summary: { pending_reviews: 7, done_reviews: 38, worker_status: "idle" },
      items: [{ movie_id: 1, title: "测试电影", total_reviews: 10, progress_percent: 20 }]
    });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();

    expect(fetchNlpMovieProgress).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain("测试电影");
    wrapper.unmount();
  });

  it("starts a movie analysis job from the card action", async () => {
    fetchNlpMovieProgress.mockResolvedValue({
      summary: { pending_reviews: 7, done_reviews: 38, worker_status: "idle" },
      items: [{ movie_id: 1, title: "测试电影", total_reviews: 10, progress_percent: 20 }]
    });
    startMovieAnalysis.mockResolvedValueOnce({ job_id: "job-9" });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();
    await wrapper.find(".start-btn").trigger("click");

    expect(startMovieAnalysis).toHaveBeenCalledWith(1, {
      batchSize: 100,
      reprocessFailed: false
    });
    wrapper.unmount();
  });
});
