import apiClient, { buildApiAbsoluteUrl } from "@/api/client";

export async function fetchMovies(page = 1, size = 20) {
  const response = await apiClient.get("/movies", { params: { page, size } });
  return response.data.data;
}

export async function createSpiderTask(payload) {
  const response = await apiClient.post("/spider/tasks", payload);
  return response.data.data;
}

export async function createGuestSpiderTask(payload) {
  const response = await apiClient.post("/spider/guest/tasks", payload);
  return response.data.data;
}

export async function appendSpiderTask(movieId, payload) {
  const response = await apiClient.post(`/spider/movies/${movieId}/append`, payload);
  return response.data.data;
}

export async function startSpiderAuthSession() {
  const response = await apiClient.post("/spider/auth/session");
  return response.data.data;
}

export async function fetchSpiderAuthSession(sessionId) {
  const response = await apiClient.get(`/spider/auth/session/${sessionId}`);
  return response.data.data;
}

export async function fetchSpiderAuthStatus() {
  const response = await apiClient.get("/spider/auth/status");
  return response.data.data;
}

export async function fetchSpiderTaskStatus(taskId) {
  const response = await apiClient.get(`/spider/tasks/${taskId}`);
  return response.data.data;
}

export async function fetchGuestSpiderTaskStatus(taskId) {
  const response = await apiClient.get(`/spider/guest/tasks/${taskId}`);
  return response.data.data;
}

export async function retrySpiderTask(taskId) {
  const response = await apiClient.post(`/spider/tasks/${taskId}/retry`);
  return response.data.data;
}

export async function fetchSpiderQrcode() {
  const response = await apiClient.get("/spider/qrcode");
  return response.data.data;
}

export async function fetchMovieReviews(movieId, page = 1, size = 20, startFromLatest = 1) {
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

export function buildGuestSpiderEventStreamUrl(taskId) {
  return buildApiAbsoluteUrl(`/spider/guest/tasks/${taskId}/events`);
}
