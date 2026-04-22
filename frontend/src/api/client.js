import axios from "axios";

import { readAuthSession } from "@/utils/auth";

const baseURL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

const apiClient = axios.create({
  baseURL,
  timeout: 20000
});

apiClient.interceptors.request.use((config) => {
  const session = readAuthSession();
  if (session?.token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${session.token}`;
  }
  return config;
});

export function buildApiAbsoluteUrl(pathname) {
  const normalized = pathname.startsWith("/") ? pathname : `/${pathname}`;
  if (baseURL.startsWith("http://") || baseURL.startsWith("https://")) {
    return `${baseURL}${normalized}`;
  }
  return `${window.location.origin}${baseURL}${normalized}`;
}

export default apiClient;
