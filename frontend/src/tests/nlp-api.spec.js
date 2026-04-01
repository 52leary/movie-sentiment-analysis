import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn()
  }
}));

import apiClient from "@/api/client";
import { fetchNlpMovieProgress, fetchNlpMovieResults, startMovieAnalysis } from "@/api/nlp";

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

    const result = await fetchNlpMovieResults(6, { limit: 20 });

    expect(apiClient.get).toHaveBeenCalledWith("/nlp/movies/6/results", {
      params: { limit: 20 }
    });
    expect(result.movie.movie_id).toBe(6);
  });

  it("requests filtered movie results", async () => {
    apiClient.get.mockResolvedValueOnce({ data: { data: { reviews: [] } } });

    await fetchNlpMovieResults(3, { limit: 20, polarity: "NEGATIVE", status: "DONE" });

    expect(apiClient.get).toHaveBeenCalledWith("/nlp/movies/3/results", {
      params: { limit: 20, polarity: "NEGATIVE", status: "DONE" }
    });
  });
});
