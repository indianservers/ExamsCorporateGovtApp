import { createContext, useCallback, useContext, useMemo, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ApiEnvelope, Portal, TokenData, User } from "@exam/shared-types";
import { createApiClient, tokenKeys } from "./api";

type AuthValue = { user: User | null; loading: boolean; login: (identifier: string, password: string) => Promise<void>; logout: (allDevices?: boolean) => Promise<void>; api: ReturnType<typeof createApiClient> };
const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ portal, children }: { portal: Portal; children: ReactNode }) {
  const api = useMemo(() => createApiClient(portal), [portal]);
  const keys = tokenKeys(portal);
  const queryClient = useQueryClient();
  const session = useQuery({ queryKey: ["session", portal], queryFn: async () => (await api.get<ApiEnvelope<User>>("/auth/me")).data.data, enabled: Boolean(localStorage.getItem(keys.access)), retry: false, staleTime: 60_000 });
  const login = useCallback(async (identifier: string, password: string) => { const response = await api.post<ApiEnvelope<TokenData>>("/auth/login", { identifier, password, portal }); localStorage.setItem(keys.access, response.data.data.access_token); localStorage.setItem(keys.refresh, response.data.data.refresh_token); queryClient.setQueryData(["session", portal], response.data.data.user); }, [api, keys.access, keys.refresh, portal, queryClient]);
  const logout = useCallback(async (allDevices = false) => { try { await api.post("/auth/logout", { refresh_token: localStorage.getItem(keys.refresh), all_devices: allDevices }); } finally { localStorage.removeItem(keys.access); localStorage.removeItem(keys.refresh); queryClient.setQueryData(["session", portal], null); } }, [api, keys.access, keys.refresh, portal, queryClient]);
  return <AuthContext.Provider value={{ user: session.data ?? null, loading: session.isLoading, login, logout, api }}>{children}</AuthContext.Provider>;
}
export function useAuth() { const value = useContext(AuthContext); if (!value) throw new Error("useAuth requires AuthProvider"); return value; }
