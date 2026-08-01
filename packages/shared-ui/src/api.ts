import axios from "axios";
import type { ApiEnvelope, Portal, TokenData } from "@exam/shared-types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

export const tokenKeys = (portal: Portal) => ({ access: `exam_${portal}_access`, refresh: `exam_${portal}_refresh` });

export function createApiClient(portal: Portal) {
  const api = axios.create({ baseURL: API_URL, timeout: 15000, headers: { "Content-Type": "application/json" } });
  const keys = tokenKeys(portal);
  let refreshPromise: Promise<string> | null = null;

  api.interceptors.request.use((config) => {
    const token = localStorage.getItem(keys.access);
    if (token) config.headers.Authorization = `Bearer ${token}`;
    return config;
  });
  api.interceptors.response.use((response) => response, async (error) => {
    const original = error.config;
    if (error.response?.status !== 401 || original?._retry || original?.url?.includes("/auth/")) return Promise.reject(error);
    original._retry = true;
    const refreshToken = localStorage.getItem(keys.refresh);
    if (!refreshToken) return Promise.reject(error);
    refreshPromise ??= axios.post<ApiEnvelope<TokenData>>(`${API_URL}/auth/refresh`, { refresh_token: refreshToken }).then(({ data }) => {
      localStorage.setItem(keys.access, data.data.access_token);
      localStorage.setItem(keys.refresh, data.data.refresh_token);
      return data.data.access_token;
    }).finally(() => { refreshPromise = null; });
    const token = await refreshPromise;
    original.headers.Authorization = `Bearer ${token}`;
    return api(original);
  });
  return api;
}

