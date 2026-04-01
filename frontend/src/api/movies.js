import apiClient, { buildApiAbsoluteUrl } from "@/api/client";

export async function fetchMovies(page = 1, size = 20) {
  const response = await apiClient.get("/movies", { params: { page, size } });
  return response.data.data;
}

export async function createSpiderTask(payload) {
  const response = await apiClient.post("/spider/tasks", payload);
  return response.data.data;
}

export async function fetchSpiderQrcode() {
  const response = await apiClient.get("/spider/qrcode");
  return response.data.data;
}

export async function fetchMovieReviews(movieId, page = 1, size = 50, startFromLatest = 1) {
  const response = await apiClient.get(`/movies/${movieId}/reviews`, {
    params: { page, size, start_from_latest: startFromLatest }
  });
  return response.data.data;
}

export async function deleteMovie(movieId) {
  const response = await apiClient.delete(`/movies/${movieId}`);
  return response.data.data;
}

export function buildMoviePosterUrl(movieId, version = "") {
  const suffix = version ? `?v=${encodeURIComponent(version)}` : "";
  return buildApiAbsoluteUrl(`/movies/${movieId}/poster${suffix}`);
}

export function buildSpiderEventStreamUrl(taskId) {
  return buildApiAbsoluteUrl(`/spider/tasks/${taskId}/events`);
}
