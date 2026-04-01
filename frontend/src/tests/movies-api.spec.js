import { buildMoviePosterUrl } from "@/api/movies";

describe("movies api helpers", () => {
  it("builds poster proxy url", () => {
    const url = buildMoviePosterUrl(6, "2026-04-01T02:23:00");
    expect(url).toContain("/movies/6/poster");
    expect(url).toContain("v=2026-04-01T02%3A23%3A00");
  });
});
