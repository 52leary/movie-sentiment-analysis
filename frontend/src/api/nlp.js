import apiClient from "@/api/client";

export async function fetchNlpMovieProgress() {
  const response = await apiClient.get("/nlp/movies/progress");
  return response.data.data;
}

export async function startMovieAnalysis(
  movieId,
  { batchSize = 100, reprocessFailed = false } = {}
) {
  const response = await apiClient.post(`/nlp/movies/${movieId}/analyze`, {
    batch_size: batchSize,
    reprocess_failed: reprocessFailed
  });
  return response.data.data;
}

export async function fetchNlpMovieResults(
  movieId,
  { limit = 50, polarity = "", status = "" } = {}
) {
  const params = { limit };
  if (polarity) {
    params.polarity = polarity;
  }
  if (status) {
    params.status = status;
  }

  const response = await apiClient.get(`/nlp/movies/${movieId}/results`, {
    params
  });
  return response.data.data;
}

export async function fetchNlpJob(jobId) {
  const response = await apiClient.get(`/nlp/jobs/${jobId}`);
  return response.data.data;
}
