import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn()
  }
}));

import apiClient from "@/api/client";
import { fetchReportOverview, fetchReportSentiment, fetchReportWordcloud } from "@/api/reports";

describe("reports api helpers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("fetches movie overview payload", async () => {
    apiClient.get.mockResolvedValueOnce({
      data: { data: { movie: { movie_id: 9 }, summary: { done_reviews: 10 } } }
    });

    const result = await fetchReportOverview(9);

    expect(apiClient.get).toHaveBeenCalledWith("/reports/movies/9/overview");
    expect(result.movie.movie_id).toBe(9);
  });

  it("fetches binary sentiment distribution", async () => {
    apiClient.get.mockResolvedValueOnce({ data: { data: { positive: 66.67, negative: 33.33 } } });

    const result = await fetchReportSentiment(6);

    expect(apiClient.get).toHaveBeenCalledWith("/reports/movies/6/sentiment");
    expect(result).toEqual({ positive: 66.67, negative: 33.33 });
  });

  it("fetches report wordcloud payload", async () => {
    apiClient.get.mockResolvedValueOnce({ data: { data: [{ name: "演技", value: 3 }] } });

    const result = await fetchReportWordcloud(3);

    expect(apiClient.get).toHaveBeenCalledWith("/reports/movies/3/wordcloud");
    expect(result).toEqual([{ name: "演技", value: 3 }]);
  });
});

