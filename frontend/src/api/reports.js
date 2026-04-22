import apiClient from "@/api/client";

export async function fetchReportOverview(movieId) {
  const response = await apiClient.get(`/reports/movies/${movieId}/overview`);
  return response.data.data;
}

export async function fetchReportSentiment(movieId) {
  const response = await apiClient.get(`/reports/movies/${movieId}/sentiment`);
  return response.data.data;
}

export async function fetchReportWordcloud(movieId) {
  const response = await apiClient.get(`/reports/movies/${movieId}/wordcloud`);
  return response.data.data;
}

