import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
type Toast = { id: number; message: string; tone: "success" | "error" | "info" };
const ToastContext = createContext<{ notify: (message: string, tone?: Toast["tone"]) => void } | null>(null);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const notify = useCallback((message: string, tone: Toast["tone"] = "info") => { const id = Date.now(); setToasts((v) => [...v, { id, message, tone }]); window.setTimeout(() => setToasts((v) => v.filter((t) => t.id !== id)), 3500); }, []);
  const value = useMemo(() => ({ notify }), [notify]);
  return <ToastContext.Provider value={value}>{children}<div className="toast-region" aria-live="polite">{toasts.map((toast) => <div className={`toast toast-${toast.tone}`} key={toast.id}>{toast.message}</div>)}</div></ToastContext.Provider>;
}
export function useToast() { const value = useContext(ToastContext); if (!value) throw new Error("useToast requires ToastProvider"); return value; }

