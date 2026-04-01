import { describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn()
  }
}));

import apiClient from "@/api/client";
import { fetchNlpMovieProgress, startMovieAnalysis } from "@/api/nlp";

describe("nlp api helpers", () => {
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
});
