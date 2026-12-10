import { QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { api, ApiError } from "./api";
import type { Config, Me } from "./api";

export const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 20_000, refetchOnWindowFocus: false } } });

type Ctx = { me: Me | null; loading: boolean; config: Config | undefined; refresh: () => Promise<unknown>; logout: () => Promise<void> };
const C = createContext<Ctx>({ me: null, loading: true, config: undefined, refresh: async () => {}, logout: async () => {} });
export const useSession = () => useContext(C);

export function SessionProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const meQ = useQuery({ queryKey: ["me"], queryFn: async () => { try { return await api<Me>("/api/auth/me"); } catch (e) { if (e instanceof ApiError && e.status === 401) return null; throw e; } } });
  const cfgQ = useQuery({ queryKey: ["config"], queryFn: () => api<Config>("/api/config") });
  const logout = async () => { await api("/api/auth/logout", { method: "POST" }); qc.clear(); await qc.invalidateQueries(); };
  return <C.Provider value={{ me: meQ.data ?? null, loading: meQ.isLoading, config: cfgQ.data, refresh: () => qc.invalidateQueries({ queryKey: ["me"] }), logout }}>{children}</C.Provider>;
}

export function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); try { localStorage.setItem("q90-theme", dark ? "dark" : "light"); } catch { /* private mode */ } }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}
