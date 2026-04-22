import apiClient from "@/api/client";

export async function login(payload) {
  const response = await apiClient.post("/auth/login", payload);
  return response.data.data;
}

export async function logout() {
  const response = await apiClient.post("/auth/logout");
  return response.data.data;
}
