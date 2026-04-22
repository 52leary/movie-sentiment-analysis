import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn()
  }
}));

import apiClient from "@/api/client";
import {
  cancelNlpJob,
  fetchNlpBackendStatus,
  fetchNlpMovieProgress,
  fetchNlpMovieResults,
  startMovieAnalysis
} from "@/api/nlp";

describe("nlp api helpers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("fetches grouped movie progress", async () => {
    apiClient.get.mockResolvedValueOnce({ data: { data: { items: [] } } });

    const result = await fetchNlpMovieProgress();

    expect(apiClient.get).toHaveBeenCalledWith("/nlp/movies/progress");
    expect(result.items).toEqual([]);
  });

  it("starts a movie analysis job", async () => {
    apiClient.post.mockResolvedValueOnce({ data: { data: { job_id: "job-1" } } });

    const result = await startMovieAnalysis(9, { batchSize: 50, reprocessFailed: true });

    expect(apiClient.post).toHaveBeenCalledWith("/nlp/movies/9/analyze", {
      batch_size: 50,
      reprocess_failed: true
    });
    expect(result.job_id).toBe("job-1");
  });

  it("fetches movie nlp results", async () => {
    apiClient.get.mockResolvedValueOnce({
      data: { data: { movie: { movie_id: 6 }, summary: { done_reviews: 1 }, reviews: [] } }
    });

    const result = await fetchNlpMovieResults(6, { page: 2, pageSize: 10 });

    expect(apiClient.get).toHaveBeenCalledWith("/nlp/movies/6/results", {
      params: { page: 2, page_size: 10, sort_by: "nlp_score", sort_order: "desc" }
    });
    expect(result.movie.movie_id).toBe(6);
  });

  it("requests filtered movie results", async () => {
    apiClient.get.mockResolvedValueOnce({ data: { data: { reviews: [] } } });

    await fetchNlpMovieResults(3, {
      page: 1,
      pageSize: 10,
      polarity: "NEGATIVE",
      status: "DONE",
      sortBy: "nlp_score",
      sortOrder: "asc",
      scoreMin: 0,
      scoreMax: 0.3
    });

    expect(apiClient.get).toHaveBeenCalledWith("/nlp/movies/3/results", {
      params: {
        page: 1,
        page_size: 10,
        polarity: "NEGATIVE",
        status: "DONE",
        sort_by: "nlp_score",
        sort_order: "asc",
        score_min: 0,
        score_max: 0.3
      }
    });
  });

  it("cancels an nlp job", async () => {
    apiClient.post.mockResolvedValueOnce({ data: { data: { job_id: "job-2", status: "CANCELLED" } } });

    const result = await cancelNlpJob("job-2");

    expect(apiClient.post).toHaveBeenCalledWith("/nlp/jobs/job-2/cancel");
    expect(result.status).toBe("CANCELLED");
  });

  it("fetches backend status", async () => {
    apiClient.get.mockResolvedValueOnce({ data: { data: { active_backend: "snownlp" } } });

    const result = await fetchNlpBackendStatus();

    expect(apiClient.get).toHaveBeenCalledWith("/nlp/backend");
    expect(result.active_backend).toBe("snownlp");
  });
});
