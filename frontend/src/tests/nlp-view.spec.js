import { flushPromises, shallowMount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/nlp", () => ({
  fetchNlpBackendStatus: vi.fn(),
  fetchNlpMovieProgress: vi.fn(),
  fetchNlpMovieResults: vi.fn(),
  startMovieAnalysis: vi.fn(),
  cancelNlpJob: vi.fn()
}));

vi.mock("element-plus", () => ({
  ElMessage: {
    success: vi.fn(),
    error: vi.fn()
  }
}));

import {
  cancelNlpJob,
  fetchNlpBackendStatus,
  fetchNlpMovieProgress,
  fetchNlpMovieResults,
  startMovieAnalysis
} from "@/api/nlp";
import NlpView from "@/views/NlpView.vue";

const stubs = {
  "el-button": { template: "<button @click=\"$emit('click')\"><slot /></button>" },
  "el-progress": { template: "<div><slot /></div>" },
  "el-tag": { template: "<span><slot /></span>" },
  "el-drawer": { template: "<div><slot /></div>" },
  "el-table": { template: "<div><slot /></div>" },
  "el-table-column": { template: "<div><slot /></div>" },
  NlpTaskProgressPanel: {
    props: ["task", "subtitle"],
    template: "<div class='current-task-stub'>{{ subtitle }}|{{ task?.statusText }}<button class='cancel-btn' @click=\"$emit('cancel')\">cancel</button></div>"
  },
  NlpMovieProgressCard: {
    props: ["item", "busyMovieId"],
    template:
      "<div><button class='start-btn' @click=\"$emit('start', item.movie_id)\">start</button><button class='view-btn' @click=\"$emit('view-results', item.movie_id)\">view</button><button class='cancel-card-btn' @click=\"$emit('cancel', item.active_task?.job_id)\">cancel-card</button></div>"
  }
};

describe("nlp view", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("loads grouped movie progress on mount", async () => {
    fetchNlpBackendStatus.mockResolvedValueOnce({
      requested_backend: "transformer",
      active_backend: "snownlp",
      model_version: "fallback:snownlp",
      detail: "ready"
    });
    fetchNlpMovieProgress.mockResolvedValueOnce({
      summary: { pending_reviews: 7, done_reviews: 38, worker_status: "idle" },
      items: [{ movie_id: 1, title: "测试电影", total_reviews: 10, progress_percent: 20 }]
    });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();

    expect(fetchNlpMovieProgress).toHaveBeenCalledTimes(1);
    expect(fetchNlpBackendStatus).toHaveBeenCalledTimes(1);
    expect(wrapper.find(".start-btn").exists()).toBe(true);
    wrapper.unmount();
  });

  it("starts a movie analysis job from the card action", async () => {
    fetchNlpBackendStatus.mockResolvedValueOnce({
      requested_backend: "snownlp",
      active_backend: "snownlp",
      model_version: "fallback:snownlp",
      detail: "ready"
    });
    fetchNlpMovieProgress
      .mockResolvedValueOnce({
        summary: { pending_reviews: 7, done_reviews: 38, worker_status: "idle" },
        items: [{ movie_id: 1, title: "测试电影", total_reviews: 10, progress_percent: 20 }]
      })
      .mockResolvedValueOnce({
        summary: { pending_reviews: 12, done_reviews: 38, worker_status: "busy" },
        items: [
          {
            movie_id: 1,
            title: "测试电影",
            total_reviews: 10,
            progress_percent: 20,
            active_task: {
              job_id: "job-9",
              status: "PENDING",
              queued_reviews: 12,
              processed_reviews: 0,
              failed_reviews: 0,
              status_text: "等待分析 0/12"
            }
          }
        ]
      });
    startMovieAnalysis.mockResolvedValueOnce({ job_id: "job-9", queued_reviews: 12, status: "PENDING" });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();
    await wrapper.find(".start-btn").trigger("click");
    await flushPromises();

    expect(startMovieAnalysis).toHaveBeenCalledWith(1, {
      batchSize: 100,
      reprocessFailed: false
    });
    expect(wrapper.find(".current-task-stub").text()).toContain("测试电影");
    expect(wrapper.find(".current-task-stub").text()).toContain("等待分析 0/12");
    wrapper.unmount();
  });

  it("opens the results drawer and loads movie results", async () => {
    fetchNlpBackendStatus.mockResolvedValueOnce({
      requested_backend: "snownlp",
      active_backend: "snownlp",
      model_version: "fallback:snownlp",
      detail: "ready"
    });
    fetchNlpMovieProgress.mockResolvedValue({
      summary: { pending_reviews: 0, done_reviews: 20, worker_status: "idle" },
      items: [
        {
          movie_id: 1,
          title: "测试电影",
          total_reviews: 10,
          done_reviews: 10,
          processing_reviews: 0,
          failed_reviews: 0,
          progress_percent: 100,
          current_job_status: "SUCCESS"
        }
      ]
    });
    fetchNlpMovieResults.mockResolvedValueOnce({
      movie: { movie_id: 1, title: "测试电影" },
      summary: { total_reviews: 10, done_reviews: 10, positive_reviews: 6, current_job_status: "SUCCESS" },
      reviews: [{ id: 9, author: "A", content: "评论", nlp_polarity: "POSITIVE" }]
    });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();
    await wrapper.find(".view-btn").trigger("click");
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

  it("refreshes results while selected movie is still running", async () => {
    fetchNlpBackendStatus.mockResolvedValueOnce({
      requested_backend: "snownlp",
      active_backend: "snownlp",
      model_version: "fallback:snownlp",
      detail: "ready"
    });
    fetchNlpMovieProgress.mockResolvedValue({
      summary: { pending_reviews: 5, done_reviews: 20, worker_status: "busy" },
      items: [
        {
          movie_id: 1,
          title: "测试电影",
          total_reviews: 10,
          done_reviews: 4,
          processing_reviews: 2,
          failed_reviews: 0,
          progress_percent: 40,
          current_job_status: "STARTED"
        }
      ]
    });
    fetchNlpMovieResults
      .mockResolvedValueOnce({
        movie: { movie_id: 1, title: "测试电影" },
        summary: { current_job_status: "STARTED", done_reviews: 4 },
        reviews: []
      })
      .mockResolvedValueOnce({
        movie: { movie_id: 1, title: "测试电影" },
        summary: { current_job_status: "STARTED", done_reviews: 6 },
        reviews: []
      });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();
    await wrapper.find(".view-btn").trigger("click");
    await flushPromises();

    await vi.advanceTimersByTimeAsync(5000);
    await flushPromises();

    expect(fetchNlpMovieResults).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  it("reloads filtered movie results when the drawer filter changes", async () => {
    fetchNlpBackendStatus.mockResolvedValueOnce({
      requested_backend: "snownlp",
      active_backend: "snownlp",
      model_version: "fallback:snownlp",
      detail: "ready"
    });
    fetchNlpMovieProgress.mockResolvedValue({
      summary: { pending_reviews: 0, done_reviews: 20, worker_status: "idle" },
      items: [
        {
          movie_id: 1,
          title: "测试电影",
          total_reviews: 10,
          done_reviews: 10,
          processing_reviews: 0,
          failed_reviews: 0,
          progress_percent: 100,
          current_job_status: "SUCCESS"
        }
      ]
    });
    fetchNlpMovieResults
      .mockResolvedValueOnce({
        movie: { movie_id: 1, title: "测试电影" },
        summary: { current_job_status: "SUCCESS", done_reviews: 10 },
        reviews: []
      })
      .mockResolvedValueOnce({
        movie: { movie_id: 1, title: "测试电影" },
        summary: { current_job_status: "SUCCESS", done_reviews: 10 },
        reviews: []
      });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();
    await wrapper.find(".view-btn").trigger("click");
    await flushPromises();

    await wrapper.vm.handleResultsFilterChange({
      polarity: "NEGATIVE",
      status: "DONE",
      sortBy: "nlp_score",
      sortOrder: "asc",
      scoreMin: 0,
      scoreMax: 0.3,
      page: 1
    });
    await flushPromises();

    expect(fetchNlpMovieResults).toHaveBeenLastCalledWith(1, {
      page: 1,
      pageSize: 10,
      polarity: "NEGATIVE",
      status: "DONE",
      sortBy: "nlp_score",
      sortOrder: "asc",
      scoreMin: 0,
      scoreMax: 0.3
    });
    wrapper.unmount();
  });

  it("cancels the current analysis task", async () => {
    fetchNlpBackendStatus.mockResolvedValueOnce({
      requested_backend: "snownlp",
      active_backend: "snownlp",
      model_version: "fallback:snownlp",
      detail: "ready"
    });
    fetchNlpMovieProgress
      .mockResolvedValueOnce({
        summary: { pending_reviews: 5, done_reviews: 20, worker_status: "busy" },
        items: [
          {
            movie_id: 1,
            title: "测试电影",
            total_reviews: 10,
            done_reviews: 4,
            processing_reviews: 2,
            failed_reviews: 0,
            progress_percent: 40,
            current_job_status: "STARTED",
            active_task: {
              job_id: "job-1",
              status: "STARTED",
              queued_reviews: 10,
              processed_reviews: 4,
              failed_reviews: 0,
              status_text: "分析中 4/10"
            }
          }
        ]
      })
      .mockResolvedValueOnce({
        summary: { pending_reviews: 0, done_reviews: 20, worker_status: "idle" },
        items: []
      });
    cancelNlpJob.mockResolvedValueOnce({ job_id: "job-1", status: "CANCELLED" });

    const wrapper = shallowMount(NlpView, { global: { stubs } });
    await flushPromises();
    await wrapper.find(".cancel-btn").trigger("click");
    await flushPromises();

    expect(cancelNlpJob).toHaveBeenCalledWith("job-1");
    expect(fetchNlpMovieProgress).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });
});
