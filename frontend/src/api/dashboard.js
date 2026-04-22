import apiClient from "@/api/client";

export async function fetchDashboardStats() {
  const response = await apiClient.get("/dashboard/stats");
  return response.data.data;
}

export async function fetchDashboardTrend() {
  const response = await apiClient.get("/dashboard/trend");
  return response.data.data;
}

export async function fetchDashboardRecent(limit = 5) {
  const response = await apiClient.get("/dashboard/recent", {
    params: { limit }
  });
  return response.data.data;
}
