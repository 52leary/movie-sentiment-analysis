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
  {
    page = 1,
    pageSize = 10,
    polarity = "",
    status = "",
    sortBy = "nlp_score",
    sortOrder = "desc",
    scoreMin = null,
    scoreMax = null
  } = {}
) {
  const params = {
    page,
    page_size: pageSize,
    sort_by: sortBy,
    sort_order: sortOrder
  };
  if (polarity) {
    params.polarity = polarity;
  }
  if (status) {
    params.status = status;
  }
  if (scoreMin !== null && scoreMin !== undefined) {
    params.score_min = scoreMin;
  }
  if (scoreMax !== null && scoreMax !== undefined) {
    params.score_max = scoreMax;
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

export async function cancelNlpJob(jobId) {
  const response = await apiClient.post(`/nlp/jobs/${jobId}/cancel`);
  return response.data.data;
}

export async function fetchNlpBackendStatus() {
  const response = await apiClient.get("/nlp/backend");
  return response.data.data;
}
